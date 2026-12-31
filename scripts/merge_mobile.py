#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把「山东移动 IPTV（SNM CDN 单播）」线路合并进 live.m3u。

数据来源：sggc/SDU-IPTV-PRO 的 SDM-Unicast.m3u（山东移动单播源，324 条）。
用法：
    python merge_mobile.py                # 合并，输出 live.m3u
    python merge_mobile.py --probe        # 合并前先探测移动线路是否可用
    python merge_mobile.py --src 本地文件  # 用本地 SNM 清单代替在线拉取

规则：
  * 频道名归一化后能对上 live.m3u 里已有频道的（CCTV-1..17、各省卫视、山东卫视等）：
    把移动线路插到该频道的第一条，播放器优先用移动线路；
  * 对不上的（山东地市台、县市台、咪视界等）：统一放进新分组「📶 18.移动线路（山东）」。
"""
import argparse
import os
import re
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LIVE = os.path.join(ROOT, "live.m3u")
SRC_URL = "https://raw.githubusercontent.com/sggc/SDU-IPTV-PRO/main/SDM-Unicast.m3u"
SRC_LOCAL = os.path.join(ROOT, "src", "SDM_SDM-Unicast.m3u")
EXTRA_GROUP = "📶 18.移动线路（山东）"
MARK = "mobile"


def norm(name: str) -> str:
    n = name.replace(" ", "").replace("\u3000", "")
    n = n.replace("高清", "").replace("超清", "").replace("标清", "")
    m = re.match(r"^CCTV(\d+)(\+)?(.*)$", n)
    if m:
        return "CCTV-%s%s%s" % (m.group(1), m.group(2) or "", m.group(3) or "")
    m = re.match(r"^CETV-?(\d+)$", n)
    if m:
        return "CETV%s" % m.group(1)
    return n


def load_src(path_or_url: str):
    if os.path.exists(path_or_url):
        txt = open(path_or_url, encoding="utf-8", errors="ignore").read()
    else:
        req = urllib.request.Request(path_or_url, headers={"User-Agent": "Mozilla/5.0"})
        txt = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
    entries = []
    lines = txt.splitlines()
    for i, l in enumerate(lines):
        if l.startswith("#EXTINF"):
            name = l.rsplit(",", 1)[-1].strip()
            url = lines[i + 1].strip() if i + 1 < len(lines) else ""
            if url.startswith("http"):
                entries.append((name, url))
    return entries


def probe(url: str) -> bool:
    r = subprocess.run(
        ["curl.exe", "-s", "-L", "-m", "8", "-o", "NUL", "-w", "%{http_code}", url],
        capture_output=True,
    )
    return r.stdout.decode().strip() == "200"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=SRC_LOCAL if os.path.exists(SRC_LOCAL) else SRC_URL)
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--in", dest="src_live", default=LIVE)
    ap.add_argument("--out", default=LIVE)
    args = ap.parse_args()

    src = load_src(args.src)
    print("移动线路源: %d 条" % len(src))
    if args.probe:
        ok = [u for n, u in src if probe(u)]
        print("探测可用: %d / %d" % (len(ok), len(src)))
        good = set(ok)
        src = [(n, u) for n, u in src if u in good]

    txt = open(args.src_live, encoding="utf-8", errors="ignore").read()
    lines = txt.splitlines()
    header = lines[0] if lines and lines[0].startswith("#EXTM3U") else "#EXTM3U"
    entries = []
    for i, l in enumerate(lines):
        if l.startswith("#EXTINF"):
            url = lines[i + 1].strip() if i + 1 < len(lines) else ""
            entries.append([l, url])

    # 每个频道的第一条 extinf 模板
    first_extinf = {}
    for ext, url in entries:
        name = ext.rsplit(",", 1)[-1].strip()
        first_extinf.setdefault(norm(name), ext)

    existing_urls = {u for _, u in entries}
    matched, unmatched = [], []
    for name, url in src:
        if url in existing_urls:
            continue
        key = norm(name)
        if key in first_extinf:
            matched.append((key, url))
        else:
            unmatched.append((name, url))

    # 把匹配到的移动线路插到对应频道最前面
    insert_at = {}
    for idx, (ext, url) in enumerate(entries):
        name = ext.rsplit(",", 1)[-1].strip()
        insert_at.setdefault(norm(name), idx)

    new_lines = [header]
    inserted = set()
    for idx, (ext, url) in enumerate(entries):
        for key, murl in matched:
            if key in insert_at and insert_at[key] == idx and key not in inserted:
                new_lines.append(first_extinf[key])
                new_lines.append(murl)
                inserted.add(key)
        new_lines.append(ext)
        new_lines.append(url)

    # 没对上的统一放到新分组
    if unmatched:
        for name, url in unmatched:
            new_lines.append(
                '#EXTINF:-1 tvg-name="%s" group-title="%s",%s' % (name, EXTRA_GROUP, name)
            )
            new_lines.append(url)

    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(new_lines) + "\n")
    print("写入 %s：原 %d 条，移动插入 %d 条，新分组 %d 条，总 %d 条" % (
        args.out, len(entries), len(inserted), len(unmatched), len(inserted) + len(unmatched) + len(entries)))


if __name__ == "__main__":
    main()
