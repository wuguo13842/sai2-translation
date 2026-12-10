#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SAI2 汉化补丁 · 单文件版
=====================================
把原来的 01.apply_cn.py（打补丁）与 02.inject_rc图标_ctypes.py（注入图标）
合并为一个可独立运行的程序，并自动从 mappings 目录挑选日期最新的词库。

启动顺序（固定）：
    1) 先建好 input_exe\\、Output_exe\\、work\\ 三个目录（缺哪个补哪个）；
    2) 在 input_exe\\ 或本程序同目录找原版 sai2.exe；找不到就停在
       “等待放入原版 sai2.exe”这一步，放好后按回车继续；
    3) 找到后才开始打补丁：
       sai2.exe + mappings\\en_cn_map_fixed_<最新日期>.txt
        -> Temp.exe（中间产物）
        -> Output_exe\\sai2.exe（含 MAINICON / SAI / SAI2-FILE 图标）

输入 EXE 查找顺序：--exe 指定 > <根>\\input_exe\\sai2.exe > 本程序同目录\\sai2.exe

用法：
    sai2_patch.exe                         自动使用默认路径
    sai2_patch.exe --map xxx.txt           指定词库
    sai2_patch.exe --exe a.exe --out b.exe 指定输入 / 输出
    sai2_patch.exe --dry-run               只解析，不写文件，也不注入图标
    sai2_patch.exe --no-icon               不注入图标

词库查找顺序：程序上层的 mappings 目录优先；找不到时用打包内嵌的 mappings（便于单独分发 exe）。
图标查找顺序：--icons 指定 > exe 同目录 图标 > 仓库 scripts/图标 > 打包内嵌。

注意：图标注入使用 Win32 API，仅能在 Windows 上运行。
"""

import argparse
import ctypes
import os
import re
import shutil
import struct
import sys
import time
import traceback
from pathlib import Path


# ==================== 退出前暂停（打包为 exe 时防止窗口一闪而过）====================
def _pause():
    """仅在打包后的 exe 上暂停，方便非开发者看清报错。"""
    if getattr(sys, 'frozen', False):
        try:
            input("按回车键退出...")
        except Exception:
            pass


def _fail(msg):
    print(msg)
    _pause()
    sys.exit(1)


def _excepthook(exc_type, exc_value, exc_tb):
    traceback.print_exception(exc_type, exc_value, exc_tb)
    _pause()


sys.excepthook = _excepthook


# ==================== 路径解析 ====================
def _app_dir():
    """当前程序所在目录（打包后为 exe 所在目录）。"""
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _find_repo_root(start):
    """从 start 向上查找包含 mappings 目录的仓库根。"""
    p = Path(start).resolve()
    for _ in range(6):
        if (p / 'mappings').is_dir():
            return p
        if p.parent == p:
            break
        p = p.parent
    return Path(start).resolve()


def _latest_map(mappings_dir):
    """取 mappings 下日期最新的 en_cn_map_fixed_????????.txt。"""
    cands = sorted(Path(mappings_dir).glob('en_cn_map_fixed_????????.txt'))
    return cands[-1] if cands else None


def _resource_path(rel):
    """打包后从 _MEIPASS 取内嵌资源，否则从脚本目录取。"""
    if getattr(sys, 'frozen', False):
        base = Path(getattr(sys, '_MEIPASS', _app_dir()))
    else:
        base = Path(__file__).resolve().parent
    return base / rel


def _resolve_icons_dir(user_arg, app_dir, repo_root):
    """图标目录优先级：命令行 > exe 同目录 图标\\ > 仓库 scripts\\图标 > 内嵌资源。"""
    if user_arg:
        return Path(user_arg)
    c = Path(app_dir) / '图标'
    if c.is_dir():
        return c
    c = Path(repo_root) / 'scripts' / '图标'
    if c.is_dir():
        return c
    return _resource_path('icons')


APP_DIR = _app_dir()
REPO_ROOT = _find_repo_root(APP_DIR)


# ==================== 图标注入（移植自 02.inject_rc图标_ctypes.py）====================
def _inject_single_ico(handle, ico_path, group_name, icon_start_id,
                       UpdateResourceW, MAKEINTRESOURCE):
    with open(ico_path, 'rb') as f:
        ico_data = f.read()

    reserved, ico_type, count = struct.unpack_from('<HHH', ico_data, 0)
    if reserved != 0 or ico_type != 1:
        print(f"[-] {ico_path} 不是有效的 .ico 文件！")
        return False, icon_start_id

    group_entries = bytearray()

    for i in range(count):
        offset = 6 + i * 16
        (width, height, color_count, reserved2, planes,
         bit_count, data_size, data_offset) = struct.unpack_from('<BBBBHHII', ico_data, offset)

        icon_data = ico_data[data_offset:data_offset + data_size]

        lpType = MAKEINTRESOURCE(3)                 # RT_ICON
        lpName = MAKEINTRESOURCE(icon_start_id + i)

        if not UpdateResourceW(handle, lpType, lpName, 0, icon_data, data_size):
            if not UpdateResourceW(handle, lpType, lpName, 1033, icon_data, data_size):
                print(f"[-] 注入 RT_ICON 失败 (尺寸: {width}x{height}, Err: {ctypes.get_last_error()})")
                return False, icon_start_id

        entry = struct.pack('<BBBBHHIH', width, height, color_count, reserved2,
                            planes, bit_count, data_size, icon_start_id + i)
        group_entries.extend(entry)

    grp_icon_data = struct.pack('<HHH', 0, 1, count) + group_entries

    lpType = MAKEINTRESOURCE(14)                    # RT_GROUP_ICON
    lpName = ctypes.c_wchar_p(group_name)

    if not UpdateResourceW(handle, lpType, lpName, 0, grp_icon_data, len(grp_icon_data)):
        if not UpdateResourceW(handle, lpType, lpName, 1033, grp_icon_data, len(grp_icon_data)):
            print(f"[-] 注入图标组 {group_name} 失败 (Err: {ctypes.get_last_error()})")
            return False, icon_start_id

    print(f"    [+] 成功注入图标组: {group_name} (包含 {count} 个尺寸)")
    return True, icon_start_id + count


def inject_icons(in_exe, out_exe, icons_dir):
    """把 in_exe 复制为 out_exe，注入三组图标，成功后删除 in_exe。"""
    from ctypes import wintypes

    in_exe = Path(in_exe)
    out_exe = Path(out_exe)
    icons_dir = Path(icons_dir)

    if not in_exe.exists():
        print(f"[-] 找不到 {in_exe}，请先生成中间文件。")
        return False

    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)

    BeginUpdateResourceW = kernel32.BeginUpdateResourceW
    BeginUpdateResourceW.argtypes = [wintypes.LPCWSTR, wintypes.BOOL]
    BeginUpdateResourceW.restype = wintypes.HANDLE

    UpdateResourceW = kernel32.UpdateResourceW
    UpdateResourceW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                wintypes.WORD, wintypes.LPVOID, wintypes.DWORD]
    UpdateResourceW.restype = wintypes.BOOL

    EndUpdateResourceW = kernel32.EndUpdateResourceW
    EndUpdateResourceW.argtypes = [wintypes.HANDLE, wintypes.BOOL]
    EndUpdateResourceW.restype = wintypes.BOOL

    def MAKEINTRESOURCE(i):
        return ctypes.cast(ctypes.c_void_p(i), wintypes.LPCWSTR)

    out_exe.parent.mkdir(parents=True, exist_ok=True)
    if out_exe.exists():
        try:
            out_exe.unlink()
        except Exception:
            pass

    print(f"[*] 正在拷贝 {in_exe} -> {out_exe}")
    shutil.copy2(in_exe, out_exe)

    icons = {
        "MAINICON": icons_dir / "MAINICON.ico",
        "SAI": icons_dir / "SAI.ico",
        "SAI2-FILE": icons_dir / "SAI2-FILE.ico",
    }

    handle = BeginUpdateResourceW(str(out_exe), False)
    if not handle:
        print(f"[-] 无法打开资源句柄 (Err: {ctypes.get_last_error()})")
        return False

    current_icon_id = 1
    for group_name, ico_file in icons.items():
        if not Path(ico_file).exists():
            print(f"[-] 找不到图标文件 {ico_file}，跳过。")
            continue
        print(f"[*] 正在处理 {group_name} ({ico_file}) ...")
        ok, current_icon_id = _inject_single_ico(handle, ico_file, group_name,
                                                 current_icon_id, UpdateResourceW, MAKEINTRESOURCE)
        if not ok:
            EndUpdateResourceW(handle, True)
            return False

    if EndUpdateResourceW(handle, False):
        print(f"[+] 所有图标注入成功！已保存至 {out_exe}")
        try:
            os.remove(in_exe)
            print(f"[*] 已删除临时文件: {in_exe}")
        except Exception:
            pass
        return True
    else:
        print(f"[-] 提交修改失败 (Err: {ctypes.get_last_error()})")
        return False


# ==================== 命令行参数 ====================
parser = argparse.ArgumentParser(description="SAI2 汉化补丁 · 单文件版（打补丁 + 图标注入）")
parser.add_argument('--exe',     default=None, help='输入 EXE（默认 input_exe\\sai2.exe，其次本程序同目录 sai2.exe）')
parser.add_argument('--map',     default=None, help='映射表（默认自动取 mappings 下日期最新）')
parser.add_argument('--out',     default=None, help='输出 EXE（默认 <仓库>\\Output_exe\\sai2.exe）')
parser.add_argument('--log',     default=None, help='日志文件（默认 <仓库>\\work\\apply_log.txt）')
parser.add_argument('--icons',   default=None, help='图标目录（默认自动查找）')
parser.add_argument('--dry-run', action='store_true', help='只解析，不写文件，也不注入图标')
parser.add_argument('--no-icon', action='store_true', help='跳过图标注入')
args = parser.parse_args()

# ==================== 工作目录（先建好再往下跑）====================
INPUT_DIR  = REPO_ROOT / 'input_exe'
OUTPUT_DIR = REPO_ROOT / 'Output_exe'
WORK_DIR   = REPO_ROOT / 'work'


def _ensure_work_dirs():
    """先建好 input_exe\\、Output_exe\\、work\\，缺哪个补哪个。"""
    created = []
    for d in (INPUT_DIR, OUTPUT_DIR, WORK_DIR):
        if not d.is_dir():
            try:
                d.mkdir(parents=True, exist_ok=True)
                created.append(d)
            except OSError as e:
                print(f"[!] 无法创建目录 {d}: {e}")
    for d in created:
        print(f"[*] 已创建目录: {d}")
    print("[*] 目录就绪：")
    print(f"      输入 {INPUT_DIR}")
    print(f"      输出 {OUTPUT_DIR}")
    print(f"      日志 {WORK_DIR}")


def _is_interactive():
    """打包成 exe，或终端已连接时，允许交互等待。"""
    if getattr(sys, 'frozen', False):
        return True
    try:
        return sys.stdin is not None and sys.stdin.isatty()
    except Exception:
        return False


def _wait_for_input_exe(target):
    """没有原版程序时，提示用户放入再回车继续；放入成功返回 True。"""
    if not _is_interactive():
        return False
    while True:
        print()
        print("=" * 58)
        print("  还没有找到原版 SAI2 程序")
        print("=" * 58)
        print(f"  请把原版 sai2.exe 放到：{target}")
        print(f"  或者与本程序放在同一目录：{APP_DIR}")
        print("  （输出目录 Output_exe 已建好；放好后按回车即开始处理，输入 q 回车退出）")
        try:
            ans = input(">> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return False
        if ans in ('q', 'quit', 'exit'):
            return False
        if target.exists() or (APP_DIR / 'sai2.exe').exists():
            return True
        print("[-] 仍未找到，请确认文件名是 sai2.exe 且放对了位置。")


_ensure_work_dirs()

# ---- 解析输入 EXE ----
if args.exe:
    exe_path = Path(args.exe)
    # 指定的文件不存在时，也停下来给一次放入机会，而不是直接报错退出
    if not exe_path.exists():
        _wait_for_input_exe(exe_path)
        if not exe_path.exists():
            # 用户可能放到了 input_exe\ 或本程序同目录，回退到这两处
            for _c in (INPUT_DIR / 'sai2.exe', APP_DIR / 'sai2.exe'):
                if _c.exists():
                    exe_path = _c
                    break
else:
    # 仓库布局 <根>\input_exe\sai2.exe；单独分发时原版 sai2.exe 与本程序同目录
    _exe_cands = (INPUT_DIR / 'sai2.exe', APP_DIR / 'sai2.exe')
    exe_path = next((c for c in _exe_cands if c.exists()), _exe_cands[0])

    # 两处都没有 → 等用户把原版程序放进 input_exe\
    if not exe_path.exists() and _wait_for_input_exe(INPUT_DIR / 'sai2.exe'):
        exe_path = next((c for c in _exe_cands if c.exists()), _exe_cands[0])

# ---- 解析映射表 ----
if args.map:
    mp = Path(args.map)
    if not mp.is_absolute() and len(mp.parts) == 1:
        cand = REPO_ROOT / 'mappings' / mp
        if cand.exists():
            mp = cand
    map_path = mp
else:
    # 磁盘 mappings 优先；把 exe 单独分发给别人时，回退到打包内嵌的 mappings
    map_path = None
    for _d in (REPO_ROOT / 'mappings', _resource_path('mappings')):
        map_path = _latest_map(_d)
        if map_path:
            break
    if map_path is None:
        _fail("[X] mappings 目录下找不到 en_cn_map_fixed_????????.txt，请用 --map 指定词库。")

out_path = Path(args.out) if args.out else (OUTPUT_DIR / 'sai2.exe')
log_path = Path(args.log) if args.log else (WORK_DIR / 'apply_log.txt')
icons_dir = _resolve_icons_dir(args.icons, APP_DIR, REPO_ROOT)

print(f"[*] 仓库根   : {REPO_ROOT}")
print(f"[*] 输入 EXE : {exe_path}")
print(f"[*] 映射表   : {map_path}")
print(f"[*] 输出 EXE : {out_path}")
print(f"[*] 日志     : {log_path}")
print(f"[*] 图标目录 : {icons_dir}")

if not exe_path.exists():
    _fail(f"[X] 找不到输入 EXE: {exe_path}\n"
          f"    请把 SAI2 原版程序放到 {INPUT_DIR / 'sai2.exe'}，\n"
          "    或把原版 sai2.exe 放在本程序同一目录，或用 --exe 指定。")

if not Path(map_path).exists():
    _fail(f"[X] 找不到映射表: {map_path}")

log_path.parent.mkdir(parents=True, exist_ok=True)

# 兼容原脚本的变量名（下列主体代码使用它们）
new_file = str(exe_path)
map_file = str(map_path)
out_file = str(out_path)
log_file = str(log_path)

# 自动分配范围的锚点字符串（原 01.apply_cn.py 第 9~10 行）
AUTO_ALLOC_ANCHOR_START = "Open [Asset Manager] dialog."
AUTO_ALLOC_ANCHOR_END   = "FPU control mode was changed by some extension program."


# ===== PE 解析：从 new.exe 自动算“文件偏移 → VA” =====
class PEInfo:
    def __init__(self, data):
        self.data = data
        self._parse()

    def _parse(self):
        d = self.data
        if len(d) < 0x40 or d[:2] != b'MZ':
            raise ValueError("不是 MZ 文件")
        e_lfanew = struct.unpack_from('<I', d, 0x3C)[0]
        if d[e_lfanew:e_lfanew+4] != b'PE\0\0':
            raise ValueError("不是 PE 文件")
        fh = e_lfanew + 4
        self.num_sections = struct.unpack_from('<H', d, fh + 2)[0]
        opt_size = struct.unpack_from('<H', d, fh + 16)[0]
        opt = fh + 20
        magic = struct.unpack_from('<H', d, opt)[0]
        if magic == 0x10B:          # PE32
            self.image_base = struct.unpack_from('<I', d, opt + 28)[0]
            self.pe32plus = False
        elif magic == 0x20B:        # PE32+
            self.image_base = struct.unpack_from('<Q', d, opt + 24)[0]
            self.pe32plus = True
        else:
            raise ValueError(f"未知 OptionalHeader Magic 0x{magic:X}")
        self.size_of_headers = struct.unpack_from('<I', d, opt + 60)[0]

        self.sections = []
        sh = opt + opt_size
        for i in range(self.num_sections):
            b = sh + i * 40
            name = d[b:b+8].rstrip(b'\0').decode('ascii', 'replace')
            vsize, vaddr, rsize, rptr = struct.unpack_from('<IIII', d, b + 8)
            self.sections.append(dict(name=name, vsize=vsize, vaddr=vaddr,
                                      rsize=rsize, rptr=rptr))

    def file_off_to_va(self, off):
        for s in self.sections:
            if s['rptr'] <= off < s['rptr'] + s['rsize']:
                rva = off - s['rptr'] + s['vaddr']
                return self.image_base + rva, s
        if off < self.size_of_headers:
            return self.image_base + off, dict(name='<headers>')
        raise ValueError(f"文件偏移 0x{off:X} 不在任何节内")

    # ===== 反向转换：从虚拟地址（VA）算出文件物理偏移 =====
    def va_to_file_off(self, va):
        rva = va - self.image_base
        for s in self.sections:
            if s['vaddr'] <= rva < s['vaddr'] + s['rsize']:
                return s['rptr'] + (rva - s['vaddr'])
        return None


# ===== 非重叠搜索 =====
# 本脚本搜索的都是长 needle（完整 UTF-16 字符串 + \x00\x00 结束符，或 8 字节指针），
# 不可能发生重叠匹配；p + n 可减少无意义扫描。
def find_all_bytes(haystack, needle):
    if not needle:
        return []
    out, start = [], 0
    n = len(needle)
    while True:
        p = haystack.find(needle, start)
        if p < 0:
            break
        out.append(p)
        start = p + n
    return out


# ===== 判断匹配位置是否是独立的 UTF-16LE 字符串 =====
def is_standalone_wstr(data, pos, byte_len):
    """判断 data[pos:pos+byte_len] 是否是独立的 UTF-16LE 字符串。"""
    if pos >= 2:
        if data[pos-2:pos] != b'\x00\x00':
            return False
    end = pos + byte_len
    if end + 2 <= len(data):
        if data[end:end+2] != b'\x00\x00':
            return False
    return True


# ===== 读 UTF-16LE 字符串，返回含 \x00\x00 结束符的总字节数 =====
def read_wstr_total(data, off, max_scan=0x10000):
    """从 off 开始按 2 字节步长找 \x00\x00，返回含结束符的总字节数；找不到返回 None"""
    end = off
    limit = min(len(data), off + max_scan)
    while end + 1 < limit:
        if data[end] == 0 and data[end+1] == 0:
            return end + 2 - off
        end += 2
    return None


# ===== 描述文件偏移所在节和 VA（给指针强写日志用）=====
def describe_file_off(pe, off):
    try:
        va, sec = pe.file_off_to_va(off)
        return f"{sec['name']} VA=0x{va:X}"
    except Exception:
        return "非节内"


# ===== 通过 VA 读取字符串 =====
def get_string_by_va(pe, data, va):
    """通过 VA 找到文件偏移，然后读 UTF-16LE 字符串。
    若字符串为空或 VA 无效返回 None。
    1000 字符上限：截断后不影响 is_english 判断（UTF-16 定长 2 字节，不会切开多字节字符）。"""
    f_off = pe.va_to_file_off(va)
    if f_off is None or f_off >= len(data) - 1:
        return None
    chars = []
    i = f_off
    while i + 1 < len(data):
        code = data[i] | (data[i+1] << 8)
        if code == 0:
            break
        chars.append(chr(code))
        i += 2
        if len(chars) > 1000:
            break
    return ''.join(chars) if chars else None


# ===== 判断是否为纯英文 =====
# 放行 \t\n\r：SAI2 存在含换行的多行英文提示（如 "Specify ...\nON..."），
#   若不放行，遇到 \n 会返回 False 导致英文槽被误判为日文跳过。
# 其余控制字符（<0x20）与非 ASCII（>0x7E）仍拒绝。
def is_english(s):
    """用于 AUTO POINTER UPDATE 自动识别日文槽，避免误伤。"""
    if not s:
        return False
    for c in s:
        if c in '\t\n\r':
            continue
        o = ord(c)
        if o < 0x20 or o > 0x7E:
            return False
    return True


# ===== 还原 07 输出的转义：字面 \t / \n → 真 tab / 换行 =====
# 与 07.extract_keys_and_text.py 的 escape_tsv() 对称。
# 英文字段内若含 tab，07 会转义成字面 \t；含换行转义成 \n。读取词库时用本函数还原，
# 这样普通区才能按真 tab 干净地切成 3 列。
def unescape_field(s):
    """还原 07 输出的转义：字面 \\t / \\n → 真 tab / 换行。"""
    return s.replace('\\t', '\t').replace('\\n', '\n')


# ===== 搜索独立 UTF-16LE 字符串的文件偏移，作为自动分配范围的锚点 =====
def find_anchor_offset(data, text, label=""):
    """在 data 里搜索独立 UTF-16LE 字符串，返回文件偏移；找不到返回 None。
    多点命中时打印位置列表提醒（使用第一处），便于排查。"""
    text_bytes = text.encode('utf-16-le')
    needle = text_bytes + b'\x00\x00'
    offsets = find_all_bytes(data, needle)
    hits = [pos for pos in offsets if is_standalone_wstr(data, pos, len(text_bytes))]
    if not hits:
        return None
    if len(hits) > 1:
        preview = ', '.join(hex(p) for p in hits[:8])
        more = ' ...' if len(hits) > 8 else ''
        print(f"ℹ️ 锚点{label}多点命中（{len(hits)} 处）：{preview}{more} —— 使用第一处 0x{hits[0]:08X}")
    return hits[0]


# ===== 在指定范围内找连续 0 的空位（2 字节对齐，前后 \x00\x00 边界） =====
def find_free_space(data, start, end, size, align=2):
    """在 [start, end) 范围内找可写入的槽位。

    要求：
      - pos 2 字节对齐（非对齐时跳到下一个对齐位，不逐字节推进）
      - pos-2:pos 是 \\x00\\x00（前界）
      - pos:pos+size 全 0（可写入）
      - pos+size:pos+size+2 是 \\x00\\x00（后界）
      - 后界贴近文件末尾无法验证时，保守返回 None
    """
    needle = b'\x00' * size
    pos = start
    while True:
        pos = data.find(needle, pos, end)
        if pos < 0:
            return None
        if pos % align != 0:
            pos = (pos + align - 1) // align * align
            continue
        if pos < 2 or data[pos-2:pos] != b'\x00\x00':
            pos += 1
            continue
        post_end = pos + size
        if post_end + 2 > len(data):
            return None  # 末尾无法验证后界，保守放弃
        if data[post_end:post_end+2] != b'\x00\x00':
            pos += 1
            continue
        return pos


# ===== 读入 new.exe =====
with open(new_file, 'rb') as _f:
    new_data = bytearray(_f.read())
orig_size = len(new_data)

# ★ 载入 PE 头，打印每节 VA_OFFSET 供核对（换版本无需再手动找指针）
pe = PEInfo(new_data)
print(f"ImageBase = 0x{pe.image_base:X}")
for s in pe.sections:
    delta = pe.image_base + s['vaddr'] - s['rptr']
    print(f"  {s['name']:8s} VA=0x{s['vaddr']:08X} Raw=0x{s['rptr']:08X} "
          f"Size=0x{s['rsize']:X}  VA_OFFSET=0x{delta:X}")

# ===== 自动搜索自动分配范围的锚点 =====
# 空串校验：find_anchor_offset('') 会搜索裸 \x00\x00，结果不可控，必须拦住。
if not AUTO_ALLOC_ANCHOR_START or not AUTO_ALLOC_ANCHOR_END:
    print("⚠️ 锚点字符串为空，自动分配禁用")
    AUTO_ALLOC_START = AUTO_ALLOC_END = None
else:
    AUTO_ALLOC_START = find_anchor_offset(new_data, AUTO_ALLOC_ANCHOR_START, " START")
    AUTO_ALLOC_END   = find_anchor_offset(new_data, AUTO_ALLOC_ANCHOR_END,   " END")

auto_alloc_enabled = (
    AUTO_ALLOC_START is not None
    and AUTO_ALLOC_END is not None
    and AUTO_ALLOC_START < AUTO_ALLOC_END
)

if not auto_alloc_enabled:
    print("⚠️ 自动分配锚点搜索失败或范围异常，自动分配功能禁用")
    if AUTO_ALLOC_START is None:
        print(f"   找不到起始锚点: {AUTO_ALLOC_ANCHOR_START!r}")
    if AUTO_ALLOC_END is None:
        print(f"   找不到结尾锚点: {AUTO_ALLOC_ANCHOR_END!r}")
    if AUTO_ALLOC_START is not None and AUTO_ALLOC_END is not None and AUTO_ALLOC_START >= AUTO_ALLOC_END:
        print(f"   范围异常: START=0x{AUTO_ALLOC_START:08X} >= END=0x{AUTO_ALLOC_END:08X}")
else:
    print(f"✓ 自动分配范围: 0x{AUTO_ALLOC_START:08X} ~ 0x{AUTO_ALLOC_END:08X} "
          f"({AUTO_ALLOC_END - AUTO_ALLOC_START} 字节)")

pairs = []
forces = []
pointer_forces = []
auto_pointers = []
auto_alloc_entries = []

FORCE_MARK = "# ===== FORCE WRITE ====="
POINTER_FORCE_MARK = "# ===== POINTER FORCE ====="
AUTO_POINTER_MARK = "# ===== AUTO POINTER UPDATE ====="
in_force = False
in_pointer_force = False
in_auto_pointer = False

# ===== 读文件：自动去 BOM，统一行尾 =====
with open(map_file, 'r', encoding='utf-8-sig') as f:
    raw_text = f.read()

raw_text = raw_text.replace('\r\n', '\n').replace('\r', '\n')

for line in raw_text.split('\n'):
    if not line.strip():
        continue

    if line.strip() == FORCE_MARK:
        in_force = True
        in_pointer_force = False
        in_auto_pointer = False
        continue

    if line.strip() == POINTER_FORCE_MARK:
        in_pointer_force = True
        in_force = False
        in_auto_pointer = False
        continue

    if line.strip() == AUTO_POINTER_MARK:
        in_auto_pointer = True
        in_force = False
        in_pointer_force = False
        continue

    stripped = line.lstrip()
    if stripped.startswith('#') or stripped.startswith('//'):
        continue

    # ===== 自动指针寻址区 =====
    if in_auto_pointer:
        p = [x for x in line.split('\t') if x.strip()]
        if len(p) < 2:
            print(f"⚠️ 自动寻址行列数不足，跳过: {line!r}")
            continue
        try:
            key_name = p[0].strip()
            target_off = int(p[1].strip(), 16)
            exclusions = set()
            if len(p) >= 3 and p[2].strip():
                parts = p[2].replace(',', ' ').split()
                for x in parts:
                    exclusions.add(int(x.strip(), 16))
            auto_pointers.append(dict(key=key_name, target_off=target_off, exclusions=exclusions))
        except Exception as e:
            print(f"⚠️ 自动寻址行解析失败: {line!r} ({e})")
        continue

    # ===== 指针强写区 =====
    if in_pointer_force:
        p = [x for x in line.split('\t') if x.strip()]
        if len(p) < 2:
            print(f"⚠️ 指针强写行列数不足，跳过: {line!r}")
            continue
        try:
            off = int(p[0].strip(), 16)
            hx = p[1].strip().replace(' ', '')
            if len(hx) != 16:
                raise ValueError(f"指针 hex 必须 16 字符(8字节)，实际 {len(hx)}: {hx!r}")
            val = bytes.fromhex(hx)
            comment = p[2].strip() if len(p) >= 3 else ''
            pointer_forces.append(dict(off=off, val=val, comment=comment))
        except Exception as e:
            print(f"⚠️ 指针强写行解析失败: {line!r} ({e})")
        continue

    # ===== 强制区 =====
    if in_force:
        p = [x for x in line.split('\t') if x.strip()]
        if len(p) < 2:
            continue
        try:
            addr_str = p[0].strip()
            cn = unescape_field(p[1])

            # 【自动分配】地址写 0x????????，由脚本在锚点范围内找空位
            if '?' in addr_str:
                col3 = p[2].strip() if len(p) >= 3 else ''
                col4 = p[3].strip() if len(p) >= 4 else ''

                # 判断第三列是「原字符串偏移」还是「键名列表」
                is_orig_off = bool(col3) and bool(re.match(r'^0x[0-9A-Fa-f]+$', col3))

                if is_orig_off:
                    # 类型 B：自动分配 + 改指向原字符串的指针
                    orig_str_off = int(col3, 16)
                    orig_ptr_bytes = None
                    if col4:
                        hx = col4.replace(' ', '')
                        if len(hx) == 16:
                            orig_ptr_bytes = bytes.fromhex(hx)
                        else:
                            print(f"⚠️ 自动分配(指针模式) 4列 hex 长度异常，忽略核对: {col4!r}")
                    entry = dict(kind='ptr', cn=cn, orig_str_off=orig_str_off,
                                 orig_ptr_bytes=orig_ptr_bytes)
                    auto_alloc_entries.append(entry)
                    print(f"✓ 自动分配(指针模式): '{cn}' → 原字符串 0x{orig_str_off:08X}")
                    continue

                # 类型 A：键名列表
                key_list = [x.strip() for x in col3.replace(', ', ',').split(',') if x.strip()]
                excl_set = set()
                if col4:
                    for x in col4.replace(', ', ',').split(','):
                        x = x.strip()
                        if x:
                            try:
                                excl_set.add(int(x, 16))
                            except ValueError:
                                print(f"⚠️ 自动分配排除地址解析失败: {x!r}")

                entry = dict(kind='keys', cn=cn, key_list=key_list, excl_set=excl_set,
                             auto_ptr_indices=[])
                for key in key_list:
                    idx = len(auto_pointers)
                    auto_pointers.append(dict(key=key, target_off=None, exclusions=excl_set))
                    entry['auto_ptr_indices'].append(idx)
                auto_alloc_entries.append(entry)
                print(f"✓ 自动分配: '{cn}' → {len(key_list)} 键名, {len(excl_set)} 排除")
                continue

            # 普通 0x 地址
            new_str_off = int(addr_str, 16)
            col3 = p[2].strip() if len(p) >= 3 else ''
            col4 = p[3].strip() if len(p) >= 4 else ''

            is_merged = bool(col3) and not re.match(r'^0x[0-9A-Fa-f]+$', col3)

            if is_merged:
                # 合并格式：地址 \t 中文 \t 键名列表 \t 排除槽列表
                key_list = [x.strip() for x in col3.replace(', ', ',').split(',') if x.strip()]
                excl_set = set()
                if col4:
                    for x in col4.replace(', ', ',').split(','):
                        x = x.strip()
                        if x:
                            try:
                                excl_set.add(int(x, 16))
                            except ValueError:
                                print(f"⚠️ 合并格式排除地址解析失败: {x!r}")

                forces.append(dict(mode='str_only', new_str_off=new_str_off, cn=cn))
                for key in key_list:
                    auto_pointers.append(dict(key=key, target_off=new_str_off, exclusions=excl_set))
                print(f"✓ 合并格式: 0x{new_str_off:08X} '{cn}' → {len(key_list)} 键名, {len(excl_set)} 排除")

            elif len(p) >= 4 and col3 and col4:
                # 原 4 列
                orig_str_off = int(col3, 16)
                hx = col4.replace(' ', '')
                if len(hx) != 16:
                    raise ValueError(f"指针 hex 必须 16 字符(8字节)，实际 {len(hx)}: {hx!r}")
                forces.append(dict(mode='auto', new_str_off=new_str_off, cn=cn,
                                   orig_str_off=orig_str_off,
                                   orig_ptr_bytes=bytes.fromhex(hx)))
            elif len(p) >= 3 and col3:
                # 原 3 列
                orig_str_off = int(col3, 16)
                forces.append(dict(mode='auto', new_str_off=new_str_off, cn=cn,
                                   orig_str_off=orig_str_off, orig_ptr_bytes=None))
            else:
                # 原 2 列
                forces.append(dict(mode='str_only', new_str_off=new_str_off, cn=cn))
        except Exception as e:
            print(f"⚠️ 强制行解析失败: {line!r} ({e})")
        continue

    # ===== 普通区 =====
    # 英文/中文内部的 tab 已在 07 里转义成字面 \t，这里 split 出的列就是干净的 3 列。
    p = line.split('\t')
    if len(p) < 3:
        print(f"⚠️ 普通行列数不足 3，跳过: {line[:80]!r}")
        continue
    if len(p) > 3:
        print(f"⚠️ 普通行列数 > 3（英文/中文含未转义 tab？），跳过: {line[:80]!r}")
        continue
    try:
        off = int(p[0].strip(), 16)
        en  = unescape_field(p[1])
        cn  = unescape_field(p[2])
        pairs.append((off, en, cn))
    except Exception as e:
        print(f"⚠️ 普通行解析失败: {line[:80]!r} ({e})")

print(f"普通名单: {len(pairs)} 对")
print(f"强制名单: {len(forces)} 对")
print(f"指针强写名单: {len(pointer_forces)} 条")
print(f"自动寻址名单: {len(auto_pointers)} 条（AUTO POINTER UPDATE 区 + FORCE WRITE 合并格式）")
print(f"自动分配条目: {len(auto_alloc_entries)} 条")

# ===== 第一步：自动指针寻址扫描（只判断，不写）=====
pending_writes = []
scan_log = []

_t_scan_start = time.perf_counter()

for idx, item in enumerate(auto_pointers):
    key_name = item['key']
    target_off = item['target_off']
    exclusions = item['exclusions']

    anchor_bytes = key_name.encode('utf-16-le') + b'\x00\x00'
    key_offsets = find_all_bytes(new_data, anchor_bytes)

    if not key_offsets:
        line = f"❌\t扫描: 找不到键名字符串 {key_name}"
        print(line); scan_log.append(line)
        continue

    found_any = False
    skipped_count = 0
    for k_off in key_offsets:
        try:
            key_va, _ = pe.file_off_to_va(k_off)
        except Exception:
            continue

        key_ptr_bytes = key_va.to_bytes(8, 'little')
        ptr_offsets = find_all_bytes(new_data, key_ptr_bytes)

        for ptr_off in ptr_offsets:
            slot_off = ptr_off + 8

            if slot_off in exclusions:
                line = f"ℹ️\t扫描: {key_name} -> 槽 0x{slot_off:08X} 已被配置排除"
                print(line); scan_log.append(line)
                skipped_count += 1
                continue

            old_val = bytes(new_data[slot_off:slot_off+8])
            old_va = int.from_bytes(old_val, 'little')

            old_str = get_string_by_va(pe, new_data, old_va)

            # 空/无效 VA 单独处理：语义上"槽没东西可改"，不是"日文槽"，跳过
            if old_str is None:
                line = f"ℹ️\t扫描: {key_name} -> 槽 0x{slot_off:08X} 指向空/无效 VA 0x{old_va:X}，跳过"
                print(line); scan_log.append(line)
                skipped_count += 1
                continue

            # 非纯英文（日文/中文等）：不覆盖用户已有翻译，跳过
            if not is_english(old_str):
                display_str = old_str if len(old_str) <= 30 else old_str[:30] + "..."
                line = f"ℹ️\t扫描: {key_name} -> 槽 0x{slot_off:08X} 指向非纯英文 '{display_str}'"
                print(line); scan_log.append(line)
                skipped_count += 1
                continue

            pending_writes.append(dict(
                auto_ptr_idx=idx,
                slot_off=slot_off,
                old_val=old_val,
                old_va=old_va,
                key_name=key_name,
            ))
            desc = describe_file_off(pe, slot_off)
            line = (f"✅\t扫描: {key_name} -> 槽 0x{slot_off:08X} ({desc}): "
                    f"纯英文，目标 VA 0x{old_va:X}，待写入")
            print(line); scan_log.append(line)
            found_any = True

    if not found_any and skipped_count == 0:
        line = f"⚠️\t扫描: 找到了 {key_name} 字符串，但未找到指向它的结构指针"
        print(line); scan_log.append(line)

_t_scan_elapsed = time.perf_counter() - _t_scan_start

print(f"\n待写入指针: {len(pending_writes)} 条")
print(f"[计时] 扫描阶段: {_t_scan_elapsed*1000:.1f} ms")

# ===== 第二步：普通名单 =====
success = 0
skip_long = 0
not_found = 0
skip_list = []
notfound_list = []

for off, en_s, cn_s in pairs:
    en_bytes = en_s.encode('utf-16-le')
    cn_bytes = cn_s.encode('utf-16-le')

    if off + len(en_bytes) <= len(new_data) and bytes(new_data[off:off+len(en_bytes)]) == en_bytes:
        pos = off
    else:
        all_pos = find_all_bytes(new_data, en_bytes)
        valid = [p for p in all_pos if is_standalone_wstr(new_data, p, len(en_bytes))]
        if not valid:
            if all_pos:
                print(f"⚠️ 0x{off:08X} {en_s!r}: 找到 {len(all_pos)} 处但均非独立字符串，跳过")
            not_found += 1
            notfound_list.append((off, en_s, cn_s))
            continue
        pos = min(valid, key=lambda p: abs(p - off)) if len(valid) > 1 else valid[0]

    if len(cn_bytes) <= len(en_bytes):
        new_data[pos:pos+len(cn_bytes)] = cn_bytes
        for k in range(len(cn_bytes), len(en_bytes)):
            new_data[pos+k] = 0
        success += 1
    else:
        skip_long += 1
        skip_list.append((off, en_s, cn_s, len(en_bytes), len(cn_bytes)))

# ===== 第三步：强制名单（普通 0x 地址）=====
force_log = []
for f in forces:
    new_str_off = f['new_str_off']
    cn = f['cn']
    cn_bytes = cn.encode('utf-16-le') + b'\x00\x00'

    if new_str_off + len(cn_bytes) > len(new_data):
        line = f"❌\t0x{new_str_off:08X}: 越界"
        print(line); force_log.append(line)
        continue

    orig_space = read_wstr_total(new_data, new_str_off)
    if orig_space is None:
        line = f"❌\t0x{new_str_off:08X}: 找不到 \\x00\\x00 结束符，跳过"
        print(line); force_log.append(line)
        continue

    need = len(cn_bytes)
    if need <= orig_space:
        force_log.append(f"✓\t空间 0x{new_str_off:08X}: 原 {orig_space}B ≥ 新 {need}B")
    else:
        region = bytes(new_data[new_str_off:new_str_off+need])
        ext = region[orig_space:]
        if all(b == 0 for b in ext):
            force_log.append(f"✓\t空间 0x{new_str_off:08X}: 原 {orig_space}B → 扩展至 {need}B，扩展区全为 0")
        else:
            first_nz = orig_space + next(i for i, b in enumerate(ext) if b != 0)
            snip_start = max(orig_space, first_nz - 8)
            snip = region[snip_start:first_nz + 8]
            line = (f"❌\t0x{new_str_off:08X}: 新串 {need}B > 原空间 {orig_space}B，"
                    f"扩展区 +0x{first_nz:X} 处有非 0 数据，跳过!\n"
                    f"\t附近字节: {snip.hex(' ')}")
            print(line); force_log.append(line)
            continue

    old_ptr_bytes = new_ptr_bytes = None
    matches = []
    new_va = None
    if f['mode'] == 'auto':
        try:
            old_va, sec_old = pe.file_off_to_va(f['orig_str_off'])
            new_va, sec_new = pe.file_off_to_va(new_str_off)
        except Exception as e:
            line = f"❌\t0x{new_str_off:08X}: PE 计算失败 {e}"
            print(line); force_log.append(line)
            continue

        old_ptr_bytes = old_va.to_bytes(8, 'little')
        new_ptr_bytes = new_va.to_bytes(8, 'little')

        if f['orig_ptr_bytes'] is not None and f['orig_ptr_bytes'] != old_ptr_bytes:
            line = f"⚠️\t0x{f['orig_str_off']:08X}: 用户 hex 与 PE 不一致，以 PE 为准"
            print(line); force_log.append(line)

        matches = find_all_bytes(new_data, old_ptr_bytes)

        force_log.append(f"🔎\t原 0x{f['orig_str_off']:08X} → VA 0x{old_va:X} [{old_ptr_bytes.hex(' ')}]")
        force_log.append(f"\t新 0x{new_str_off:08X} → VA 0x{new_va:X} [{new_ptr_bytes.hex(' ')}]")
        force_log.append(f"\t命中 {len(matches)} 处: {[hex(m) for m in matches]}")

    show_len = min(40, orig_space)
    orig_hex = bytes(new_data[new_str_off:new_str_off+show_len]).hex(' ')

    new_data[new_str_off:new_str_off+len(cn_bytes)] = cn_bytes
    line = f"✅\t字符串 0x{new_str_off:08X}: {cn!r} ({len(cn_bytes)}B)"
    print(line); force_log.append(line)
    force_log.append(f"\t原: {orig_hex}")

    if f['mode'] == 'auto':
        if not matches:
            line = f"❌\t找不到旧指针 {old_ptr_bytes.hex()}，指针未改"
            print(line); force_log.append(line)
        else:
            for pos in matches:
                old = bytes(new_data[pos:pos+8])
                new_data[pos:pos+8] = new_ptr_bytes
                try:
                    slot_va, slot_sec = pe.file_off_to_va(pos)
                    slot_desc = f"槽VA 0x{slot_va:X} {slot_sec['name']}"
                except Exception:
                    slot_desc = "槽VA 未知"
                line = (f"✅\t指针 0x{pos:08X} [{slot_desc}]: {old.hex(' ')} → "
                        f"{new_ptr_bytes.hex(' ')} (目标 VA 0x{new_va:X})")
                print(line); force_log.append(line)

# ===== 第四步：自动分配 0x???????? 的空位并写入 =====
alloc_log = []
if not auto_alloc_enabled and auto_alloc_entries:
    line = f"⚠️\t自动分配: 锚点搜索失败，跳过 {len(auto_alloc_entries)} 条自动分配条目"
    print(line); alloc_log.append(line)
else:
    for entry in auto_alloc_entries:
        cn = entry['cn']
        cn_bytes = cn.encode('utf-16-le') + b'\x00\x00'
        need = len(cn_bytes)

        alloc_off = find_free_space(new_data, AUTO_ALLOC_START, AUTO_ALLOC_END, need, align=2)
        if alloc_off is None:
            line = (f"❌\t自动分配: '{cn}' ({need}B) 在 "
                    f"0x{AUTO_ALLOC_START:08X} ~ 0x{AUTO_ALLOC_END:08X} 内找不到连续空白")
            print(line); alloc_log.append(line)
            continue

        try:
            alloc_va, sec = pe.file_off_to_va(alloc_off)
        except Exception as e:
            line = f"❌\t自动分配: 0x{alloc_off:08X} 算 VA 失败 {e}"
            print(line); alloc_log.append(line)
            continue

        new_data[alloc_off:alloc_off+need] = cn_bytes
        entry['alloc_off'] = alloc_off
        entry['alloc_va'] = alloc_va
        entry['alloc_sec'] = sec

        if entry['kind'] == 'keys':
            for idx in entry['auto_ptr_indices']:
                auto_pointers[idx]['target_off'] = alloc_off

        line = (f"🆕\t自动分配({entry['kind']}): '{cn}' ({need}B) → 文件 0x{alloc_off:08X} "
                f"({sec['name']} VA=0x{alloc_va:X})")
        print(line); alloc_log.append(line)

# ===== 第五步：统一写入指针 =====
write_log = []

# 5a. pending_writes（键名模式）
# 若槽已指向目标（合并格式的常见情况），记录为 ℹ️ 而不是 ✅，避免误读为"改了但没变"
for w in pending_writes:
    idx = w['auto_ptr_idx']
    slot_off = w['slot_off']
    old_val = w['old_val']
    old_va = w['old_va']
    key_name = w['key_name']

    ap = auto_pointers[idx]
    target_off = ap['target_off']
    if target_off is None:
        line = f"⚠️\t写入: {key_name} -> 槽 0x{slot_off:08X} 目标地址未确定，跳过"
        print(line); write_log.append(line)
        continue

    try:
        target_va, _ = pe.file_off_to_va(target_off)
        target_ptr_bytes = target_va.to_bytes(8, 'little')
    except Exception as e:
        line = f"❌\t写入: {key_name} -> 槽 0x{slot_off:08X} 目标 0x{target_off:X} 算 VA 失败 {e}"
        print(line); write_log.append(line)
        continue

    new_data[slot_off:slot_off+8] = target_ptr_bytes
    desc = describe_file_off(pe, slot_off)
    if old_val == target_ptr_bytes:
        line = (f"ℹ️\t写入: {key_name} -> 槽 0x{slot_off:08X} ({desc}): "
                f"已指向目标 VA 0x{target_va:X}，无需修改")
    else:
        line = (f"✅\t写入: {key_name} -> 槽 0x{slot_off:08X} ({desc}): "
                f"目标 VA 0x{old_va:X} → 0x{target_va:X}\n"
                f"\t字节: {old_val.hex(' ')} → {target_ptr_bytes.hex(' ')}")
    print(line); write_log.append(line)

# 5b. auto_alloc_entries 的 ptr 模式
# 同样区分 no-op 与实际修改
for entry in auto_alloc_entries:
    if entry['kind'] != 'ptr':
        continue
    if 'alloc_off' not in entry:
        line = f"⚠️\t写入(指针): '{entry['cn']}' 未分配地址，跳过"
        print(line); write_log.append(line)
        continue

    orig_str_off = entry['orig_str_off']
    try:
        old_va, sec_old = pe.file_off_to_va(orig_str_off)
    except Exception as e:
        line = f"❌\t写入(指针): 原字符串 0x{orig_str_off:08X} 算 VA 失败 {e}"
        print(line); write_log.append(line)
        continue

    old_ptr_bytes = old_va.to_bytes(8, 'little')
    if entry['orig_ptr_bytes'] is not None and entry['orig_ptr_bytes'] != old_ptr_bytes:
        line = (f"⚠️\t写入(指针): 用户 hex {entry['orig_ptr_bytes'].hex()} "
                f"与 PE 算出 {old_ptr_bytes.hex()} 不一致，以 PE 为准")
        print(line); write_log.append(line)

    new_ptr_bytes = entry['alloc_va'].to_bytes(8, 'little')
    matches = find_all_bytes(new_data, old_ptr_bytes)
    if not matches:
        line = f"❌\t写入(指针): '{entry['cn']}' 找不到旧指针 {old_ptr_bytes.hex()}"
        print(line); write_log.append(line)
        continue

    for pos in matches:
        old = bytes(new_data[pos:pos+8])
        new_data[pos:pos+8] = new_ptr_bytes
        try:
            slot_va, slot_sec = pe.file_off_to_va(pos)
            slot_desc = f"槽VA 0x{slot_va:X} {slot_sec['name']}"
        except Exception:
            slot_desc = "槽VA 未知"
        if old == new_ptr_bytes:
            line = (f"ℹ️\t写入(指针): '{entry['cn']}' 槽 0x{pos:08X} [{slot_desc}]: "
                    f"已指向目标 VA 0x{entry['alloc_va']:X}，无需修改")
        else:
            line = (f"✅\t写入(指针): '{entry['cn']}' 槽 0x{pos:08X} [{slot_desc}]: "
                    f"目标 VA 0x{old_va:X} → 0x{entry['alloc_va']:X}\n"
                    f"\t字节: {old.hex(' ')} → {new_ptr_bytes.hex(' ')}")
        print(line); write_log.append(line)

# ===== 第六步：指针强写 =====
ptr_log = []
for item in pointer_forces:
    off = item['off']
    val = item['val']
    comment = item['comment']

    if off + 8 > len(new_data):
        line = f"❌\t指针强写 0x{off:08X}: 越界 (文件大小 0x{len(new_data):X})"
        print(line); ptr_log.append(line)
        continue

    old = bytes(new_data[off:off+8])
    desc = describe_file_off(pe, off)
    new_data[off:off+8] = val

    if old == val:
        line = (f"ℹ️\t指针强写 0x{off:08X} ({desc}): "
                f"{old.hex(' ')} == {val.hex(' ')}  (原值与新值相同)")
    else:
        line = (f"✅\t指针强写 0x{off:08X} ({desc}): "
                f"{old.hex(' ')} → {val.hex(' ')}")
    if comment:
        line += f"  # {comment}"
    print(line); ptr_log.append(line)

# ===== 写日志 =====
with open(log_file, 'w', encoding='utf-8') as f:
    f.write(f"=== 普通: 成功 {success}, 跳过 {skip_long}, 未找到 {not_found} ===\n\n")
    for off, en_s, cn_s, en_len, cn_len in skip_list:
        f.write(f"跳过 0x{off:08X}\t英({en_len}B): {en_s!r}\t中({cn_len}B): {cn_s!r}\n")
    for off, en_s, cn_s in notfound_list:
        f.write(f"未找到 0x{off:08X}\t{en_s!r}\n")
    f.write(f"\n=== 强制 {len(forces)} 条 ===\n\n")
    for line in force_log:
        f.write(line + '\n')
    f.write(f"\n=== 扫描 {len(auto_pointers)} 条 ===\n\n")
    for line in scan_log:
        f.write(line + '\n')
    f.write(f"\n=== 自动分配 {len(auto_alloc_entries)} 条 ===\n\n")
    for line in alloc_log:
        f.write(line + '\n')
    f.write(f"\n=== 写入 {len(pending_writes) + len([e for e in auto_alloc_entries if e['kind']=='ptr'])} 条 ===\n\n")
    for line in write_log:
        f.write(line + '\n')
    f.write(f"\n=== 指针强写 {len(pointer_forces)} 条 ===\n\n")
    for line in ptr_log:
        f.write(line + '\n')

print(f"\n普通: 成功 {success}, 跳过 {skip_long}, 未找到 {not_found}")
print(f"强制: {len(forces)} 条")
print(f"扫描: {len(pending_writes)} 条待写入")
print(f"自动分配: {len(auto_alloc_entries)} 条")
print(f"指针强写: {len(pointer_forces)} 条")
print(f"日志: {log_file}")

# 文件大小断言：本脚本只做原地补丁，绝不改变文件大小
# 若普通区逻辑将来被改动导致扩容，此断言会立即报错，避免生成损坏的 PE
assert len(new_data) == orig_size, f"文件大小变化: {orig_size} → {len(new_data)}"

# ==================== 输出与图标注入 ====================
if args.dry_run:
    print("[dry-run] 未写文件，未注入图标")
else:
    out_path.parent.mkdir(parents=True, exist_ok=True)

    tmp_exe = REPO_ROOT / "Temp.exe"
    with open(tmp_exe, 'wb') as f:
        f.write(new_data)
    print(f"[*] 中间文件: {tmp_exe}")

    if args.no_icon:
        if out_path.exists():
            out_path.unlink()
        shutil.move(str(tmp_exe), str(out_path))
        print(f"[2/2] --no-icon: 已输出 {out_path}")
        print(f"[+] 完成: {out_path}")
    else:
        print("[2/2] 正在注入图标 ...")
        ok = inject_icons(tmp_exe, out_path, icons_dir)
        if not ok:
            _fail("[-] 图标注入失败")
        print(f"[+] 完成: {out_path}")

if getattr(sys, 'frozen', False) and len(sys.argv) == 1:
    _pause()
