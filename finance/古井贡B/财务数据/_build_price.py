# -*- coding: utf-8 -*-
"""古井贡B 批价跟踪.csv ← 事实编年 knowledge/companies/古井贡B/2026.md 里的「批价快照·古20」行。

非年报来源：读数来自新浪财经「酒价内参」（daily-news 跑批逐日记入事实编年，行内带一手接口链接）。
只取各快照行的**终端零售均价**一档（编年标题读数）；出厂（打款）价、开票价至今未取得 →
倒挂无法判定，留空。批价档读数零星且多为转载站口径，档位不可与终端档互减（见 README），本表不收。

用法：python3 _build_price.py
"""
import csv
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SRC = os.path.join(ROOT, "knowledge", "companies", "古井贡B", "2026.md")
PAT = re.compile(r"终端零售均价(?:档）)?\s*\*{0,2}\s*(\d{3,4})(?![\d,.])")


def main():
    rows = []
    with open(SRC, encoding="utf-8") as f:
        for ln in f:
            if not ln.startswith("| 20") or "古20" not in ln or "批价快照" not in ln:
                continue
            date = ln.split("|")[1].strip()
            m = PAT.search(ln)
            if not m:
                continue
            rows.append((date, int(m.group(1))))
    rows.sort()
    dup = {d for d, _ in rows if sum(1 for x, _ in rows if x == d) > 1}
    if dup:
        raise SystemExit(f"同一日期出现多条快照：{sorted(dup)}")
    with open(os.path.join(HERE, "批价跟踪.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["日期", "产品", "出厂价(元/瓶)", "读数(元/瓶)", "口径档位", "来源"])
        for d, v in rows:
            w.writerow([d, "古20(52度500ml)", "", v, "终端零售均价", "新浪酒价内参(事实编年2026)"])
    print(f"写出 批价跟踪.csv：{len(rows)} 个交易日读数，{rows[0][0]} ~ {rows[-1][0]}，"
          f"区间 {min(v for _, v in rows)}–{max(v for _, v in rows)} 元")


if __name__ == "__main__":
    main()
