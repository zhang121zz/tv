#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按「国内频道在前、国际频道在后」整理直播清单（live9.m3u / live.m3u）。

规则：
  * 分组按名称前导序号排序：1.央视 → 2.卫视 → 3.地方-*（含县市台）→ 4.娱乐
    → 5.体育 → 6.音乐 → 7.4K专区 → 8.少儿 → 9.纪录 → 10.电影 → 11.港澳台
    （以上为国内），随后 12.国际·亚洲 → 13.欧洲 → 14.美洲 → 15.其他
    → 16.需代理 → 17.欧美电影（国际部分统一排在最后）；
  * 前缀 emoji 不同但序号+名称相同的分组视为同一个分组（如 🎥 10.电影 与
    🎬 10.电影），合并到先出现的那个组名；
  * 组内条目顺序保持不变。

用法：
    python reorder_groups.py [--in live9.m3u] [--out live9.m3u] [file ...]
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT = os.path.join(ROOT, "live9.m3u")

# 分组名拆分：<emoji 前缀><序号>.<名称>
G_RE = re.compile(r'group-title="([^"]*)"')


def gkey(group: str):
    """'🎥 10.电影' -> (10, '10.电影')；取不到序号则排到最后。"""
    m = re.search(r"(\d+)\s*[.、]\s*(.+)$", group)
    if not m:
        return (999, group)
    return (int(m.group(1)), "%d.%s" % (int(m.group(1)), m.group(2)))


def split_entries(lines):
    entries = []
    cur = None
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        if s.startswith("#EXTINF"):
            cur = s
        elif s.startswith("#"):
            continue  # 其他指令行原样丢弃
        elif cur is not None:
            entries.append((cur, s))
            cur = None
    return entries


def reorder(path, out_path=None):
    out_path = out_path or path
    lines = open(path, encoding="utf-8", errors="ignore").read().splitlines()
    entries = split_entries(lines)

    # 组名规范：key -> 首次出现的原始组名
    canon = {}
    for extinf, _url in entries:
        m = G_RE.search(extinf)
        grp = m.group(1) if m else ""
        k = gkey(grp)
        if k not in canon:
            canon[k] = grp

    groups = {}   # canon group -> [(extinf, url)]
    for extinf, url in entries:
        m = G_RE.search(extinf)
        grp = m.group(1) if m else ""
        k = gkey(grp)
        want = canon[k]
        if want != grp:
            if m:
                extinf = G_RE.sub('group-title="%s"' % want, extinf, count=1)
        groups.setdefault(want, []).append((extinf, url))

    order = sorted(groups.keys(), key=lambda g: (gkey(g)[0], list(groups.keys()).index(g)))
    # 同序号内：3.地方-* 在前，3.地方-县市台压后；其余按首次出现顺序
    def sort_key(g):
        n, name = gkey(g)
        sub = 0
        if n == 3 and "县市台" in name:
            sub = 1
        return (n, sub, list(groups.keys()).index(g))

    order = sorted(groups.keys(), key=sort_key)

    out = ["#EXTM3U"]
    for g in order:
        for extinf, url in groups[g]:
            out.append(extinf)
            out.append(url)
    txt = "\n".join(out) + "\n"
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(txt)

    print("%s: %d 条, %d 个分组" % (os.path.basename(out_path), len(entries), len(order)))
    for g in order:
        print("  %4d %s" % (len(groups[g]), g))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", default=DEFAULT)
    ap.add_argument("--out", dest="out", default=None)
    ap.add_argument("files", nargs="*")
    a = ap.parse_args()
    if a.files:
        for f in a.files:
            reorder(f)
    else:
        reorder(a.src, a.out)


if __name__ == "__main__":
    main()
