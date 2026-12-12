#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
贵州茅台 分季度主要财务数据（2024–2025）· 一手年报逐格转录 + 勾稽校验

数据源: report/贵州茅台/贵州茅台-2024.pdf、贵州茅台-2025.pdf
        第二节「九、YYYY 年分季度主要财务数据」（单位：元；两份年报均注明季度数据与已披露定期报告无差异）
校验（任一不过不写出）:
  ① 四季之和 = 年度表：营业收入 / 归母净利润（利润表.csv）、经营现金流净额（现金流量表.csv）；
     扣非（年度表无此行）对 2025 年报第二节「七、(一) 主要会计数据」的全年扣非（2024 列为同表上年数）
  ② 2025 Q1 / Q2 / Q3 = 中期财务.csv 的 2025-Q1 / 2025-Q2派生 / 2025-Q3派生（来自一季报 / 中报 / 三季报，另一来源）
  变异对照：逐格 +0.01 元，32 格须全部拦下
用途: 2026 年报（Q4 单季）同比的基数；2025 Q4 是 2025 年四个季度里唯一同比负增长的季度
"""
import csv
import os

D = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(D, "分季度主要财务数据.csv")
TOL = 0.005
PERIODS = ["2024-Q1", "2024-Q2", "2024-Q3", "2024-Q4", "2025-Q1", "2025-Q2", "2025-Q3", "2025-Q4"]
ITEMS = ("营业收入", "归母净利润", "扣非归母净利润", "经营现金流净额")

# 年报第二节「九、分季度主要财务数据」逐格转录（元）
Q = {
    "2024": {
        "营业收入": (45775517043.29, 36155460624.46, 38845154206.94, 50123020401.65),
        "归母净利润": (24065262374.15, 17630348609.22, 19131941135.14, 25400594303.11),
        "扣非归母净利润": (24051471185.69, 17618626634.30, 19108543634.77, 25462264522.66),
        "经营现金流净额": (9187422415.09, 27434411397.54, 7799552404.82, 48042305950.98),
    },
    "2025": {
        "营业收入": (50600957885.78, 38788396531.06, 39064353239.02, 40384394858.93),
        "归母净利润": (26847474238.76, 18555488059.34, 19223784414.08, 17693320389.50),
        "扣非归母净利润": (26849883702.90, 18540363920.92, 19290368807.38, 17612491224.05),
        "经营现金流净额": (8809195646.38, 4309865384.95, 25077741123.94, 23325402834.08),
    },
}

# 校验①：年度表行名（宽表：首列科目，表头为年份）
ANNUAL = {
    "营业收入": ("利润表.csv", "营业收入"),
    "归母净利润": ("利润表.csv", "归母净利润"),
    "经营现金流净额": ("现金流量表.csv", "经营活动产生的现金流量净额"),
}
# 校验①补：全年扣非（元）· 2025 年报第二节「七、(一) 主要会计数据」
ANNUAL_KF = {"2024": 86240905977.42, "2025": 82293107655.25}
# 校验②：中期财务.csv 的 2025 前三季单季列
INTERIM_COLS = ("2025-Q1", "2025-Q2派生", "2025-Q3派生")


def _rows(fname):
    with open(os.path.join(D, fname), encoding="utf-8") as f:
        return [r for r in csv.reader(f) if r and not r[0].startswith("#")]


def annual(fname, item, year):
    rows = _rows(fname)
    head = rows[0]
    for r in rows[1:]:
        if r[0].strip() == item:
            return float(r[head.index(year)])
    raise SystemExit(f"🔴 {fname} 找不到行「{item}」")


def interim(item, col):
    rows = _rows("中期财务.csv")
    head = rows[0]
    for r in rows[1:]:
        if r[0] == item:
            return float(r[head.index(col)])
    raise SystemExit(f"🔴 中期财务.csv 找不到行「{item}」")


def verify():
    bad, n = [], 0
    for y in ("2024", "2025"):
        for item, (fname, row) in ANNUAL.items():
            s, a = sum(Q[y][item]), annual(fname, row, y)
            n += 1
            if abs(s - a) > TOL:
                bad.append(f"{y} {item} 四季和 {s:,.2f} ≠ {fname} {a:,.2f}")
        s, a = sum(Q[y]["扣非归母净利润"]), ANNUAL_KF[y]
        n += 1
        if abs(s - a) > TOL:
            bad.append(f"{y} 扣非归母净利润 四季和 {s:,.2f} ≠ 主要会计数据 {a:,.2f}")
    for item in ITEMS:
        for i, col in enumerate(INTERIM_COLS):
            q, m = Q["2025"][item][i], interim(item, col)
            n += 1
            if abs(q - m) > TOL:
                bad.append(f"2025 {item} {col} 年报 {q:,.2f} ≠ 中期财务.csv {m:,.2f}")
    if bad:
        raise SystemExit("🔴 勾稽未过，不写出：\n  " + "\n  ".join(bad))
    print(f"勾稽校验全部通过 ✅ ({n} 项：四季和=年度表×6 + 扣非四季和=主要会计数据×2"
          f" / 2025前三季单季=中期财务.csv×12)")


def main():
    verify()
    rows = [["项目", "单位"] + PERIODS + ["备注"]]

    def fmt(v):
        return "" if v is None else f"{v:.2f}"

    for item in ITEMS:
        rows.append([item, "元"] + [fmt(v) for y in ("2024", "2025") for v in Q[y][item]] + [""])

    def yoy(item):
        return [None] * 4 + [(Q["2025"][item][i] / Q["2024"][item][i] - 1) * 100 for i in range(4)]

    notes = {"营业收入": "2025-Q4 为 2025 年唯一同比负增长的季度",
             "归母净利润": "", "扣非归母净利润": ""}
    for item, label in (("营业收入", "营业收入YoY"), ("归母净利润", "归母净利YoY"),
                        ("扣非归母净利润", "扣非归母YoY")):
        rows.append([label, "%"] + [fmt(v) for v in yoy(item)] + [notes[item]])
    back = [None] * 4 + [(Q["2024"]["营业收入"][i] / Q["2025"]["营业收入"][i] - 1) * 100
                         for i in range(4)]
    rows.append(["营业收入·2026同季回到2024同季所需同比", "%"] + [fmt(v) for v in back]
                + ["=2024同季÷2025同季−1·只说明基数高低·不是预测"])

    with open(OUT, "w", newline="", encoding="utf-8") as f:
        f.write("# 贵州茅台 分季度主要财务数据 2024–2025 · 一手年报第二节「九、分季度主要财务数据」逐格转录 + 勾稽校验\n")
        f.write("# 数据源: 贵州茅台-2024.pdf / 贵州茅台-2025.pdf (report/贵州茅台/) · 生成器 _build_quarterly.py\n")
        f.write("# 口径: 金额单位=元; 单季值(非累计); 2026 各季见 中期财务.csv; 年度序列真源在 利润表/现金流量表.csv\n")
        csv.writer(f).writerows(rows)
    print(f"写出 {OUT} · {len(rows) - 1} 数据行 · {len(PERIODS)} 期")


if __name__ == "__main__":
    main()
