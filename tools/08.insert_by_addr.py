#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
insert_by_addr.py —— 把 01.txt 的条目「按地址顺序」并入主表，且主表原有顺序一行都不动。

规则
  1. 主表的每一行（数据行、// 注释、# 分区标题、空行）都保持原样、原位、原相对顺序，
     不做任何重排、不搬移、不删除。
  2. 01.txt 中带地址的行按地址数值升序（0x / 0X 大小写不敏感）逐条归位：
     插到主表里「第一个地址不小于它的行」之前；
     若某条的地址比主表里所有地址都大，则追加到表尾。
  3. 地址相同（理论上不该出现）时以主表为准，01 的行插在该行之后，不改动主表已有行。

用法
  python3 insert_by_addr.py                        # 默认：01.txt + en_cn_map_fixed_20261216.txt
                                                   #      -> en_cn_map_fixed_20261216_inserted.txt
  python3 insert_by_addr.py -s 01.txt -t 主表.txt -o 结果.txt
  python3 insert_by_addr.py --mode append          # 01 排好序后整体接在主表之后
  python3 insert_by_addr.py --inplace              # 结果直接写回主表（写前自动备份 .bak）
"""

import argparse
import os
import re
import shutil
import sys

ADDR_RE = re.compile(r'^0[Xx][0-9A-Fa-f]+')


def addr_of(line):
    """取行首的 0x/0X 地址，返回整数；不是地址行则返回 None。"""
    m = ADDR_RE.match(line)
    if not m:
        return None
    try:
        return int(m.group(0), 16)
    except ValueError:
        return None


def read_lines(path):
    """按行读取，保留每行原有的换行符与制表符，绝不改动内容。"""
    with open(path, 'r', encoding='utf-8') as f:
        return f.readlines()


def build_entries(src_path):
    """读出源文件里所有带地址的行，按地址升序稳定排序。"""
    entries = []
    for raw in read_lines(src_path):
        text = raw.rstrip('\n').rstrip('\r')
        a = addr_of(text)
        if a is not None:
            entries.append((a, text))
    entries.sort(key=lambda t: t[0])
    return entries


def merge_insert(table_lines, entries):
    """主表顺序不动，把条目按地址插到「第一个地址不小于它的行」之前。"""
    anchors = []  # (在主表中的行号, 地址)，按文件顺序排列
    for i, raw in enumerate(table_lines):
        a = addr_of(raw.rstrip('\n').rstrip('\r'))
        if a is not None:
            anchors.append((i, a))

    groups = {}   # 目标行号 -> 插入到该行之前的行列表
    tail = []     # 地址比主表所有地址都大的，追加到表尾
    for a, text in entries:
        j = 0
        while j < len(anchors) and anchors[j][1] < a:
            j += 1
        if j == len(anchors):
            tail.append(text + '\n')
        else:
            row, av = anchors[j]
            if av == a:                      # 同地址：插在主表该行之后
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
    """主表原样保留，条目按地址升序整体接在主表之后。"""
    return fix_newlines(list(table_lines) + [t + '\n' for _, t in entries])


def fix_newlines(lines):
    """主表末行可能本来没有换行符；只要它后面还接了新行，就补一个换行，避免两行粘连。"""
    for k in range(len(lines) - 1):
        if not lines[k].endswith('\n'):
            lines[k] = lines[k] + '\n'
    return lines


def main():
    ap = argparse.ArgumentParser(
        description='把源文件的条目按地址顺序并入主表，主表原有顺序保持不变。')
    ap.add_argument('-s', '--src', default='01.txt', help='待并入的源文件（默认 01.txt）')
    ap.add_argument('-t', '--table', default='en_cn_map_fixed_20261216.txt',
                    help='主表文件（默认 en_cn_map_fixed_20261216.txt）')
    ap.add_argument('-o', '--out', default=None,
                    help='输出文件（默认 主表名 + _inserted.txt）')
    ap.add_argument('--mode', choices=['insert', 'append'], default='insert',
                    help='insert=按地址插到对应位置（默认）；append=整体接在主表之后')
    ap.add_argument('--inplace', action='store_true',
                    help='结果写回主表（自动备份为 主表名.bak）')
    args = ap.parse_args()

    if not os.path.exists(args.table):
        sys.exit('找不到主表：%s' % args.table)
    if not os.path.exists(args.src):
        sys.exit('找不到源文件：%s' % args.src)

    table_lines = read_lines(args.table)
    entries = build_entries(args.src)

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

    print('主表行数      : %d' % len(table_lines))
    print('并入条目数    : %d' % len(entries))
    print('输出总行数    : %d' % len(out_lines))
    print('并入方式      : %s' % ('按地址插到对应位置' if args.mode == 'insert'
                                      else '按地址排序后接在主表之后'))
    print('结果文件      : %s' % out_path)


if __name__ == '__main__':
    main()
