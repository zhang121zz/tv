#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把山东移动单播源按频道名覆盖进 live9.m3u（不新建分组）。

规则：
  * 频道名能对上移动源的：只保留一条，URL 换成移动单播源，分组沿用原条目；
  * 对不上的：原条目原样保留；
  * 移动独有的频道：按源分组归入现有分组；
  * 去掉之前合并时加的「18.移动线路（山东）」分组。

用法：
    python apply_mobile.py [--in live9.m3u] [--out live9.m3u]
"""
import argparse
import collections
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LIVE = os.path.join(ROOT, "live9.m3u")
SRC = os.path.join(ROOT, "src", "SDM_SDM-Unicast.m3u")
MOBILE_MARK = "chinamobile.com"

# 原名 -> 移动源名（规范化后仍对不上的别名）
ALIAS = {
    "QTV-2": "青岛QTV-2",
    "QTV-5": "青岛QTV-5",
    "山东教育": "山东教育卫视",
    "烟台新闻综合": "烟台新闻",
}

# 移动源分组 -> 目标分组
GMAP = {
    "央视频道": "📺 1.央视",
    "卫视频道": "📡 2.卫视",
    "山东频道": "🌅 3.地方-山东",
    "市级频道": "📻 3.地方-县市台",
    "咪视界": "🎬 10.电影",
    "特色频道": "🎭 4.娱乐",
    "其他频道": "🎭 4.娱乐",
}
CITY_GROUPS = {"潍坊", "济宁", "德州", "临沂", "烟台", "泰安", "济南",
               "青岛", "淄博", "滨州", "聊城", "菏泽", "日照"}
DEFAULT_GROUP = "📻 3.地方-县市台"


def norm(name: str) -> str:
    n = name.replace(" ", "").replace("\u3000", "")
    n = n.replace("高清", "").replace("超清", "").replace("标清", "")
    m = re.match(r"^CCTV-?(\d+)(\+)?(.*)$", n)
    if m:
        return "CCTV-%s%s%s" % (m.group(1), m.group(2) or "", m.group(3) or "")
    m = re.match(r"^CETV-?(\d+)$", n)
    if m:
        return "CETV%s" % m.group(1)
    return n


def key(name: str) -> str:
    k = norm(name)
    return ALIAS.get(k, k)


def name_of(extinf: str) -> str:
    return extinf.split(",", 1)[1].strip() if "," in extinf else ""


def group_of(extinf: str) -> str:
    m = re.search(r'group-title="([^"]*)"', extinf)
    return m.group(1) if m else ""


def with_group(extinf: str, group: str) -> str:
    if re.search(r'group-title="[^"]*"', extinf):
        return re.sub(r'group-title="[^"]*"', 'group-title="%s"' % group, extinf, count=1)
    return extinf.replace("#EXTINF:-1", '#EXTINF:-1 group-title="%s"' % group, 1)


def read_entries(path):
    entries = []
    lines = open(path, encoding="utf-8", errors="ignore").read().splitlines()
    for i, l in enumerate(lines):
        if l.startswith("#EXTINF"):
            url = lines[i + 1].strip() if i + 1 < len(lines) else ""
            if url.startswith("http"):
                entries.append((l.strip(), url))
    return entries


def read_src_groups(path):
    """移动源里每个频道名对应的源分组。"""
    g = {}
    lines = open(path, encoding="utf-8", errors="ignore").read().splitlines()
    for i, l in enumerate(lines):
        if l.startswith("#EXTINF"):
            nm = name_of(l)
            grp = group_of(l)
            url = lines[i + 1].strip() if i + 1 < len(lines) else ""
            if url.startswith("http"):
                g.setdefault(key(nm), grp)
    return g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src_live", default=LIVE)
    ap.add_argument("--out", default=LIVE)
    ap.add_argument("--src", default=SRC)
    args = ap.parse_args()

    entries = read_entries(args.src_live)
    src_groups = read_src_groups(args.src) if os.path.exists(args.src) else {}

    mobile = {}   # key -> (name, url, extinf)
    for extinf, url in entries:
        if MOBILE_MARK in url:
            k = key(name_of(extinf))
            if k not in mobile:
                mobile[k] = (name_of(extinf), url, extinf)

    out = ["#EXTM3U"]
    seen = set()
    replaced = 0
    dropped = 0
    kept = 0

    for extinf, url in entries:
        if MOBILE_MARK in url:
            continue  # 移动线路统一在后面按 key 重新落位
        k = key(name_of(extinf))
        if k in mobile:
            if k in seen:
                dropped += 1
                continue
            seen.add(k)
            replaced += 1
            out.append(extinf)
            out.append(mobile[k][1])
        else:
            kept += 1
            out.append(extinf)
            out.append(url)

    added = 0
    for k, (name, url, extinf) in mobile.items():
        if k in seen:
            continue
        grp = src_groups.get(k, "")
        if grp in CITY_GROUPS:
            grp = "📻 3.地方-县市台"
        target = GMAP.get(grp, DEFAULT_GROUP)
        out.append(with_group(extinf, target))
        out.append(url)
        added += 1
        seen.add(k)

    txt = "\n".join(out) + "\n"
    open(args.out, "w", encoding="utf-8", newline="\n").write(txt)

    cnt = collections.Counter(group_of(l) for l in out if l.startswith("#EXTINF"))
    print("原条目 %d | 覆盖(移动替换) %d | 去掉重复 %d | 保留原样 %d | 移动独有新增 %d | 输出 %d"
          % (len(entries), replaced, dropped, kept, added, sum(cnt.values())))
    print("移动线路总数:", sum(1 for l in out if MOBILE_MARK in l))
    for g, n in cnt.most_common(40):
        print("  %4d %s" % (n, g))


if __name__ == "__main__":
    main()
