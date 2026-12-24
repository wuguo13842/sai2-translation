#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
insert_by_addr.py —— 把 01.txt 的条目「按地址顺序」并入主表，且主表原有顺序一行都不动。

================== 判重规则（主键 = 地址 addr）==================
  1. 主表已有该地址          → 跳过（主表为主，不管英文是什么）
  2. 英文相同但地址不同      → 视为不同条目，正常插入（关键：不误杀）
  3. 源文件内部同地址重复    → 只保留第一条
  4. 英文为空 / 格式异常     → 不参与判重，直接保留

================== 其他规则 ==================
  - 主表每一行（数据行、// 注释、# 分区标题、空行）保持原样、原位、原相对顺序。
  - 01.txt 中带地址的行按地址升序逐条归位：插到「第一个地址不小于它的行」之前；
    比主表所有地址都大的，追加到表尾。
  - 地址相同时以主表为准，01 的行插在该行之后。
  - 自动从 01.apply_cn.py 提取 FORCE WRITE / AUTO POINTER UPDATE / POINTER FORCE
    的地址/键名/中文作为排除集，命中则跳过。

================== 用法 ==================
  # 1) 最简单：同目录下放 01.txt 和主表，直接跑
  python insert_by_addr.py

  # 2) 显式指定源/主表/输出
  python insert_by_addr.py -s 01.txt -t en_cn_map_fixed_20261216.txt -o result.txt

  # 3) 就地更新主表（写前自动备份为 主表.bak）
  python insert_by_addr.py --inplace

  # 4) 01 条目排序后整体接在主表之后（不按地址插入）
  python insert_by_addr.py --mode append

  # 5) 显式指定 01.apply_cn.py 的路径（提取排除集）
  python insert_by_addr.py --exclude-01-py ../scripts/01.apply_cn.py

  # 6) 关闭 01 排除逻辑（只做 addr 判重）
  python insert_by_addr.py --no-exclude-01-py

  # 7) 中文匹配也纳入排除（更严格，可能误杀，看跳过清单确认）
  python insert_by_addr.py --exclude-by-cn

  # 8) 关闭判重（全部按规则插入，退回原始行为）
  python insert_by_addr.py --no-dedup

  # 9) 主表里 // 注释行的地址不计入"已存在"（默认计入）
  python insert_by_addr.py --ignore-comment-dup

================== 参数一览 ==================
  -s, --src              源文件（默认 01.txt）
  -t, --table            主表（默认 en_cn_map_fixed_20261216.txt）
  -o, --out              输出文件（默认 主表名 + _inserted.txt）
  --mode                 insert（默认，按地址插入）| append（整体追加）
  --inplace              结果写回主表（自动 .bak 备份）
  --no-dedup             关闭 addr 判重
  --ignore-comment-dup   主表 // 注释行不计入已存在地址
  --exclude-01-py PATH   显式指定 01.apply_cn.py 路径
  --no-exclude-01-py     禁用 01 排除逻辑
  --exclude-by-cn        中文匹配也纳入排除（默认关）

================== 输出示例 ==================
  [排除集] 从 01.apply_cn.py 加载: 地址 2 条, 键名 11 条, 中文 10 条
  主表行数          : 1287
  源文件条目数      : 34
  跳过总计          : 9
  实际并入条目数    : 25
  输出总行数        : 1312
  结果文件          : en_cn_map_fixed_20261216_inserted.txt

  === 跳过清单（按原因统计）===
    [  4]  主表已存在 (addr 相同)
    [  2]  源文件内部重复 (addr 相同)
    [  2]  排除: 地址在 01 特殊区段
    [  1]  排除: 英文在 01 键名区段
  ...
"""

import argparse
import os
import re
import shutil
import sys
from collections import Counter

ADDR_RE = re.compile(r'^0[Xx][0-9A-Fa-f]+')
IDENT_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')


def addr_of(line):
    m = ADDR_RE.match(line)
    if not m:
        return None
    try:
        return int(m.group(0), 16)
    except ValueError:
        return None


def read_lines(path):
    with open(path, 'r', encoding='utf-8') as f:
        return f.readlines()


def _split_fields(body):
    parts = body.split('\t')
    if len(parts) < 2:
        return None
    addr_str = parts[0].strip()
    en = parts[1].strip()
    if not ADDR_RE.match(addr_str) or not en:
        return None
    try:
        a = int(addr_str, 16)
    except ValueError:
        return None
    return a, en


def _extract_cn(body):
    parts = body.split('\t')
    if len(parts) < 3:
        return None
    cn = parts[2].strip()
    return cn if cn else None


def extract_pair(line, include_comments=True):
    text = line.rstrip('\n').rstrip('\r').strip()
    if not text:
        return None
    if text.startswith('//'):
        if not include_comments:
            return None
        text = text[2:].lstrip()
    if not ADDR_RE.match(text):
        return None
    return _split_fields(text)


def collect_addrs(lines, include_comments=True):
    """扫描主表，收集所有出现过的地址（整数集合）。"""
    s = set()
    for ln in lines:
        text = ln.rstrip('\n').rstrip('\r').strip()
        if not text:
            continue
        if text.startswith('//'):
            if not include_comments:
                continue
            text = text[2:].lstrip()
        a = addr_of(text)
        if a is not None:
            s.add(a)
    return s


def parse_01_py_excludes(py_path):
    """从 01.apply_cn.py 提取排除集。返回 dict(addr, en, cn)。"""
    with open(py_path, 'r', encoding='utf-8-sig', errors='replace') as f:
        lines = f.readlines()

    excl_addr, excl_en, excl_cn = set(), set(), set()
    mode = None
    for line in lines:
        s = line.strip()
        if '===== FORCE WRITE =====' in s:
            mode = 'force'; continue
        if '===== AUTO POINTER UPDATE =====' in s:
            mode = 'auto_ptr'; continue
        if '===== POINTER FORCE =====' in s:
            mode = 'ptr_force'; continue
        if mode is not None and s.startswith('# ====='):
            mode = None; continue
        if s == '"""' or s == "'''" or s.startswith('"""') or s.startswith("'''"):
            mode = None; continue
        if mode is None or not s or s.startswith('//') or s.startswith('#'):
            continue

        parts = line.rstrip('\n').rstrip('\r').split('\t')

        if mode == 'force':
            if len(parts) < 2:
                continue
            addr_str = parts[0].strip()
            cn = parts[1].strip() if len(parts) >= 2 else ''
            if cn:
                excl_cn.add(cn)
            if addr_str.upper().startswith('0X') and '?' not in addr_str:
                try:
                    excl_addr.add(int(addr_str, 16))
                except ValueError:
                    pass
            for p in parts[2:]:
                for k in re.split(r'[,\s]+', p.strip()):
                    k = k.strip()
                    if not k or k.upper().startswith('0X'):
                        continue
                    if IDENT_RE.match(k):
                        excl_en.add(k)

        elif mode == 'auto_ptr':
            if len(parts) < 2:
                continue
            key = parts[0].strip()
            if key and IDENT_RE.match(key):
                excl_en.add(key)

        elif mode == 'ptr_force':
            if len(parts) < 2:
                continue
            addr_str = parts[0].strip()
            if addr_str.upper().startswith('0X') and '?' not in addr_str:
                try:
                    excl_addr.add(int(addr_str, 16))
                except ValueError:
                    pass

    return dict(addr=excl_addr, en=excl_en, cn=excl_cn)


def build_entries(src_path):
    entries = []
    for raw in read_lines(src_path):
        text = raw.rstrip('\n').rstrip('\r')
        a = addr_of(text)
        if a is not None:
            entries.append((a, text))
    entries.sort(key=lambda t: t[0])
    return entries


def filter_duplicates(entries, existing_addrs, extra_excl=None, excl_by_cn=False):
    """
    主键 = 地址。
      1) 01 排除集 addr 命中 → 跳过
      2) 01 排除集 en 命中 → 跳过
      3) 01 排除集 cn 命中（仅 excl_by_cn=True） → 跳过
      4) 主表已有该 addr → 跳过（主表为主，英文不参与判断）
      5) 源内 addr 重复 → 只保留第一条
    返回 (kept, skipped)。
    """
    kept = []
    skipped = []
    seen_in_src = set()

    for a, text in entries:
        info = _split_fields(text)
        en = info[1] if info else ''

        if extra_excl:
            if a in extra_excl['addr']:
                skipped.append((a, text, en, '排除: 地址在 01 特殊区段'))
                continue
            if en and en in extra_excl['en']:
                skipped.append((a, text, en, '排除: 英文在 01 键名区段'))
                continue
            if excl_by_cn:
                cn = _extract_cn(text)
                if cn and cn in extra_excl['cn']:
                    skipped.append((a, text, en, f'排除: 中文在 01 强制区段 ({cn!r})'))
                    continue

        if a in existing_addrs:
            skipped.append((a, text, en, '主表已存在 (addr 相同)'))
            continue
        if a in seen_in_src:
            skipped.append((a, text, en, '源文件内部重复 (addr 相同)'))
            continue

        seen_in_src.add(a)
        kept.append((a, text))

    return kept, skipped


def merge_insert(table_lines, entries):
    anchors = []
    for i, raw in enumerate(table_lines):
        a = addr_of(raw.rstrip('\n').rstrip('\r'))
        if a is not None:
            anchors.append((i, a))

    groups = {}
    tail = []
    for a, text in entries:
        j = 0
        while j < len(anchors) and anchors[j][1] < a:
            j += 1
        if j == len(anchors):
            tail.append(text + '\n')
        else:
            row, av = anchors[j]
            if av == a:
                groups.setdefault(row + 1, []).append(text + '\n')
            else:
                groups.setdefault(row, []).append(text + '\n')

    out = []
    for i, raw in enumerate(table_lines):
        if i in groups:
            out.extend(groups[i])
        out.append(raw)
    out.extend(tail)
    return fix_newlines(out)


def merge_append(table_lines, entries):
    return fix_newlines(list(table_lines) + [t + '\n' for _, t in entries])


def fix_newlines(lines):
    for k in range(len(lines) - 1):
        if not lines[k].endswith('\n'):
            lines[k] = lines[k] + '\n'
    return lines


def main():
    ap = argparse.ArgumentParser(
        description='把源文件条目按地址顺序并入主表，主表原有顺序不变。',
        epilog=__doc__,                                          # 把顶部 docstring 附在 -h 末尾
        formatter_class=argparse.RawDescriptionHelpFormatter,    # 保留换行
    )
    ap.add_argument('-s', '--src', default='01.txt',
                    metavar='FILE',
                    help='待并入的源文件 (默认: 01.txt)')
    ap.add_argument('-t', '--table', default='en_cn_map_fixed_20261216.txt',
                    metavar='FILE',
                    help='主表文件 (默认: en_cn_map_fixed_20261216.txt)')
    ap.add_argument('-o', '--out', default=None,
                    metavar='FILE',
                    help='输出文件 (默认: 主表名 + _inserted.txt；--inplace 时为 主表.bak 回写主表)')
    ap.add_argument('--mode', choices=['insert', 'append'], default='insert',
                    help='insert=按地址插到对应位置 (默认)；append=源文件按地址排序后整体追加到主表之后')
    ap.add_argument('--inplace', action='store_true',
                    help='结果写回主表 (写前自动备份为 主表名.bak)')
    ap.add_argument('--no-dedup', action='store_true',
                    help='关闭 addr 判重 (所有条目按规则插入，不做已存在/源内重复检查)')
    ap.add_argument('--ignore-comment-dup', action='store_true',
                    help='判断主表重复时不把 // 注释行的地址计入 (默认计入)')
    ap.add_argument('--exclude-01-py', default=None,
                    metavar='PATH',
                    help='显式指定 01.apply_cn.py 路径以提取排除集 (默认: 自动探测脚本同目录)')
    ap.add_argument('--no-exclude-01-py', action='store_true',
                    help='禁用 01.apply_cn.py 排除逻辑 (只做 addr 判重)')
    ap.add_argument('--exclude-by-cn', action='store_true',
                    help='中文匹配也纳入排除 (默认只按地址和英文键名匹配；可能误杀，建议配合跳过清单确认)')
    args = ap.parse_args()

    # ↓↓↓ 以下和上一版完全相同，不用改 ↓↓↓
    if not os.path.exists(args.table):
        sys.exit('找不到主表：%s' % args.table)
    if not os.path.exists(args.src):
        sys.exit('找不到源文件：%s' % args.src)

    table_lines = read_lines(args.table)
    entries = build_entries(args.src)
    total_in = len(entries)

    extra_excl = None
    if not args.no_exclude_01_py:
        py_path = args.exclude_01_py
        if py_path is None:
            here = os.path.dirname(os.path.abspath(__file__))
            cand = os.path.join(here, '01.apply_cn.py')
            if os.path.exists(cand):
                py_path = cand
        if py_path:
            if os.path.exists(py_path):
                extra_excl = parse_01_py_excludes(py_path)
                print(f'[排除集] 从 {os.path.basename(py_path)} 加载: '
                      f'地址 {len(extra_excl["addr"])} 条, '
                      f'键名 {len(extra_excl["en"])} 条, '
                      f'中文 {len(extra_excl["cn"])} 条')
            elif args.exclude_01_py:
                print(f'⚠️ 指定的 01.apply_cn.py 不存在: {py_path}')
        else:
            print('[排除集] 未找到 01.apply_cn.py，跳过 01 排除逻辑')

    skipped = []
    if not args.no_dedup:
        existing_addrs = collect_addrs(
            table_lines,
            include_comments=not args.ignore_comment_dup)
        entries, skipped = filter_duplicates(
            entries, existing_addrs,
            extra_excl=extra_excl,
            excl_by_cn=args.exclude_by_cn)

    if args.mode == 'insert':
        out_lines = merge_insert(table_lines, entries)
    else:
        out_lines = merge_append(table_lines, entries)

    out_path = args.out
    if out_path is None:
        out_path = args.table + '.inserted.txt' if args.inplace else \
            re.sub(r'\.txt$', '_inserted.txt', args.table)
    if args.inplace:
        shutil.copyfile(args.table, args.table + '.bak')
        out_path = args.table

    with open(out_path, 'w', encoding='utf-8') as f:
        f.writelines(out_lines)

    print('主表行数          : %d' % len(table_lines))
    print('源文件条目数      : %d' % total_in)
    if not args.no_dedup:
        print('跳过总计          : %d' % len(skipped))
    print('实际并入条目数    : %d' % len(entries))
    print('输出总行数        : %d' % len(out_lines))
    print('结果文件          : %s' % out_path)

    if skipped:
        print()
        print('=== 跳过清单（按原因统计）===')
        for r, c in Counter(s[3] for s in skipped).most_common():
            print(f'  [{c:>3}]  {r}')
        print()
        for a, text, en, reason in skipped:
            print(f'  0x{a:08X}  en={en!r:20}  [{reason}]')


if __name__ == '__main__':
    main()
    