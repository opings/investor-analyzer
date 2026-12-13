# -*- coding: utf-8 -*-
"""古井贡B 附注类台账 → 分红与融资.csv、存货构成.csv、经营现金流调整.csv、控股股东持股.csv（校验不过不写出）

分红与融资.csv（宣派口径，按分红所属年度；与 财务比率.csv「当年分红率」的现金流已付口径不同）
  - 年度方案：2005-2020 取年报「近三年现金分红」表（相邻年报重叠年份须一致）；2021-2025 取当年年报
    「本报告期利润分配」现金分红金额；2001-2004 取当年年报利润分配预案原文。
  - 中期方案：年报只在次年提到，取公告（见 INTERIM，来源列写公告编号），并用年报披露的「全年合计占归母比例」反算核对。
  - 股权融资：1996 B 股 / A 股上市公告书、2011 年报、2024-025 募集资金结项公告。
存货构成.csv：年报「存货分类」附注的期末账面余额 / 跌价准备 / 账面价值；账面价值合计须 = 资产负债表.csv 存货。
用法：python3 _build_notes.py [--check]
"""
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from _extract_from_pdf import layout_pages, REPORT  # noqa: E402

NUM = re.compile(r"-?\d{1,3}(?:,\d{3})*\.\d{2}")


def text_of(year):
    name = "古井贡B-2010-补充后.pdf" if year == 2010 else f"古井贡B-{year}.pdf"
    return "\f".join(layout_pages(os.path.join(REPORT, name), 1, 999))


def num(s):
    return float(s.replace(",", ""))


def load_row(csv_name, key):
    with open(os.path.join(HERE, csv_name), encoding="utf-8") as f:
        rows = list(csv.reader(f))
    hdr = next(r for r in rows if r and r[0] == "科目")
    row = next(r for r in rows if r and r[0] == key)
    return {int(y): (float(v) if v else None) for y, v in zip(hdr[1:], row[1:])}


# ---------- 分红 ----------
TABLE_ROW = re.compile(r"^\s*(\d{4})\s*年(?:度)?\s+([\d,]+\.\d{2})\s+(-?[\d,]+\.\d{2})\s+([\d.]+)\s*%", re.M)
# 2001-2004 年报原文（预案句）；金额为原文数字
EARLY = {
    2001: ("每 10 股派人民币 2.0 元(含税)", 47_000_000.0, "2001 年报第七节「本年度利润分配预案」：共分配股利 4,700 万元"),
    2002: ("每 10 股派人民币 1.0 元(含税)", 23_500_000.0, "2002 年报利润分配预案；2003 年报追溯调整为「资产负债表日后提议分配的现金股利」2,350 万元"),
    2003: ("不分配", 0.0, "2003 年报第七节：本年不进行利润分配，也不进行公积金转增股本"),
    2004: ("不分配", 0.0, "2004 年报：考虑到 2004 年亏损幅度较大……本年度不进行利润分配和公积金转增股本"),
}
INTERIM = {  # 中期方案：(金额, 方案, 来源)
    2024: (528_600_000.0, "每 10 股派 10.00 元（含税）", "公告 2024-024 预案；2025 年报「2024 年中期利润分派方案……2025 年 2 月份实施完毕」"),
    2025: (528_600_000.0, "每 10 股派 10.00 元（含税）", "cninfo 2026-02-02 实施公告（id 1224960539）；2025 年报「结合 2025 年中期分红方案……合计 65.53%」反算核对"),
    2026: (528_600_000.0, "每 10 股派 10.00 元（含税）", "公告 2026-025 预案，2026-11-26 临时股东会通过（2026-028）；实施公告截至 2026-12-11 未发"),
}
PAYOUT_TOTAL = {2024: 57.49, 2025: 65.53}  # 年报原文「全年合计占归母比例」（%）


def dividends():
    errs, by_year = [], {}
    for y in range(2008, 2021):            # 三年表：2008 年报起
        for m in TABLE_ROW.finditer(text_of(y)):
            fy, amt, par, pct = int(m.group(1)), num(m.group(2)), num(m.group(3)), float(m.group(4))
            if fy < y - 3 or fy > y:      # 2008-2011 年报列的是上年往前三年，2012 起含本年
                continue
            if fy in by_year and abs(by_year[fy][0] - amt) > 0.005:
                errs.append(f"{fy} 年度分红：{by_year[fy][2]} 记 {by_year[fy][0]}，{y} 年报记 {amt}")
            if fy not in by_year or fy == y:   # 以本年年报为准（归母口径与当年一致）
                by_year[fy] = (amt, par, f"{y} 年报「近三年现金分红」表", pct)
    for y in range(2021, 2026):            # 2021 起年报不再印三年表
        t = text_of(y)
        m = re.search(r"现金分红金额（元）\s*\n?\s*（含税）\s+([\d,]+\.\d{2})", t)
        if not m:
            errs.append(f"{y} 年报找不到「现金分红金额（元）（含税）」")
            continue
        by_year[y] = (num(m.group(1)), None, f"{y} 年报「本报告期利润分配」现金分红金额（含税）", None)
    par = load_row("利润表.csv", "归母净利润")
    rows = []
    for fy in range(2001, 2027):
        annual = None
        if fy in EARLY:
            plan, amt, src = EARLY[fy]
            annual = (amt, src, plan)
        elif fy in by_year:
            amt, _p, src, _pct = by_year[fy]
            annual = (amt, src, "")
        elif fy <= 2025:
            errs.append(f"{fy} 年度分红缺来源")
        if annual:
            rows.append(["宣派分红·年度", fy, annual[2], annual[0], par.get(fy), annual[1]])
        if fy in INTERIM:
            amt, plan, src = INTERIM[fy]
            rows.append(["宣派分红·中期", fy, plan, amt, par.get(fy), src])
    # 反算核对：年报披露的全年合计占比
    for fy, pct in PAYOUT_TOTAL.items():
        tot = sum(r[3] for r in rows if r[1] == fy)
        mine = tot / par[fy] * 100
        if abs(mine - pct) > 0.006:
            errs.append(f"{fy} 全年合计 {tot} / 归母 {par[fy]} = {mine:.2f}% ≠ 年报 {pct}%")
    # 三年表自带比例核对（表内金额 ÷ 表内归母）
    for fy, (amt, p, src, pct) in by_year.items():
        if p and pct is not None and abs(amt / p * 100 - pct) > 0.006:
            errs.append(f"{fy} {src}：{amt}/{p} 与表内比例 {pct}% 不符")
    return rows, errs


EQUITY = [
    ["股权融资", 1996, "B 股首发 6,000 万股 × 3.92 元", 235_200_000.0, "1996 年 B 股上市公告书：募集资金 23,520 万元（毛额）"],
    ["股权融资", 1996, "A 股首发 2,000 万股 × 8.48 元（含职工股 200 万股）", 165_684_000.0,
     "1996 年 A 股上市公告书：股本 20,000,000 元 + 资本公积 145,684,000 元（净额）"],
    ["股权融资", 2011, "非公开发行 1,680 万股", 1_260_000_000.0, "2011 年报：募集资金总额 126,000 万元（毛额；现金流量表吸收投资收到的现金为净额口径）"],
    ["股权融资", 2021, "非公开发行 2,500 万股 × 200 元", 4_954_342_074.85, "公告 2024-025：募集资金净额 4,954,342,074.85 元"],
]


# ---------- 存货 ----------
INV_LABELS = {"原材料及包装物": "原材料及包装物", "自制半成品及在产品": "自制半成品及在产品",
              "库存商品": "库存商品", "产成品": "库存商品"}


def inventory():
    errs, out = [], {}
    bs = load_row("资产负债表.csv", "存货")
    tons = load_row("产销量.csv", "期末半成品酒(含基酒)库存(吨)")
    for y in range(2015, 2026):
        lines = text_of(y).splitlines()
        start = next(i for i, ln in enumerate(lines) if re.search(r"合并财务报表(主要)?项目(注释|附注)", ln.replace(" ", "")))
        got = {}
        for ln in lines[start:]:
            lab = NUM.sub("", ln).replace(" ", "").replace("-", "")
            if lab in INV_LABELS and INV_LABELS[lab] not in got:
                nums = [num(x) for x in NUM.findall(ln)]
                if len(nums) == 3:
                    gross, prov, net = nums
                elif len(nums) == 2:          # 跌价准备印「-」或空白
                    gross, prov, net = nums[0], 0.0, nums[1]
                else:
                    continue
                if abs(gross - prov - net) > 0.005:
                    errs.append(f"{y} {lab}：{gross} − {prov} ≠ {net}")
                got[INV_LABELS[lab]] = (gross, prov, net)
            if len(got) == 3:
                break
        if len(got) != 3:
            errs.append(f"{y} 存货分类只找到 {sorted(got)}")
            continue
        net_sum = sum(v[2] for v in got.values())
        if abs(net_sum - bs[y]) > 0.005:
            errs.append(f"{y} 存货账面价值合计 {net_sum} ≠ 资产负债表 {bs[y]}")
        out[y] = got
    rows = []
    for item in ("原材料及包装物", "自制半成品及在产品", "库存商品"):
        rows.append([f"{item}·账面余额(元)"] + [out[y][item][0] if y in out else None for y in range(2015, 2026)])
    rows.append(["跌价准备合计(元)"] + [sum(v[1] for v in out[y].values()) if y in out else None for y in range(2015, 2026)])
    rows.append(["账面价值合计(元)＝资产负债表存货"] + [sum(v[2] for v in out[y].values()) if y in out else None
                                            for y in range(2015, 2026)])
    rows.append(["自制半成品及在产品÷期末半成品酒吨数(元/吨)"] +
                [(out[y]["自制半成品及在产品"][0] / tons[y]) if (y in out and tons.get(y)) else None for y in range(2015, 2026)])
    return rows, errs


# ---------- 经营现金流里的受限存款 ----------
# 公司把「不可提前支取的结构性存款 / 定期存款」与「开票质押的定期存款、票据保证金」的存入记入
# 「支付的其他与经营活动有关的现金」、收回记入「收到的其他与经营活动有关的现金」（2019 年报 MD&A 原文说明）。
RESTRICT_ITEMS = {
    "收回": ["受限货币资金收回"],
    "存入·开票质押": ["用于开具应付票据而质押的定期存款或存放"],
    "存入·结构性及定期": ["不可提前支取的结构性定期存款及定期存款"],
}


def restricted():
    errs, cur, prev = [], {}, {}
    for y in range(2020, 2026):
        lines = text_of(y).splitlines()
        for key, labels in RESTRICT_ITEMS.items():
            for i, ln in enumerate(lines):
                lab = NUM.sub("", ln).replace(" ", "")
                if lab in labels:
                    nums = NUM.findall(ln) or NUM.findall(lines[i + 1])
                    if len(nums) == 2:
                        cur[(key, y)], prev[(key, y - 1)] = num(nums[0]), num(nums[1])
                        break
    for (key, y), v in prev.items():          # Y 年报上期列 = Y-1 年报本期列（2019 只有 2020 年报上期列）
        if (key, y) in cur and abs(cur[(key, y)] - v) > 0.005:
            errs.append(f"{key} {y}：本期列 {cur[(key, y)]} ≠ 次年年报上期列 {v}")
    vals = {**prev, **cur}
    years = list(range(2019, 2026))
    ocf = load_row("现金流量表.csv", "经营活动产生的现金流量净额")
    par = load_row("利润表.csv", "归母净利润")
    rows = []
    for key in RESTRICT_ITEMS:
        rows.append([f"{key}(元)"] + [vals.get((key, y), 0.0) for y in years])
    net = [vals.get(("收回", y), 0.0) - vals.get(("存入·开票质押", y), 0.0) - vals.get(("存入·结构性及定期", y), 0.0)
           for y in years]
    rows.append(["受限存款净额＝收回−存入(元)"] + net)
    rows.append(["经营活动产生的现金流量净额·报表(元)"] + [ocf[y] for y in years])
    adj = [ocf[y] - n for y, n in zip(years, net)]
    rows.append(["剔除受限存款后经营现金流(元)"] + adj)
    rows.append(["归母净利润(元)"] + [par[y] for y in years])
    rows.append(["剔除后现金含量"] + [a / par[y] for a, y in zip(adj, years)])
    # 2019 年报 MD&A：剔除后经营活动现金流量净额 1,997,247,063.45 元
    if abs(adj[0] - 1_997_247_063.45) > 0.005:
        errs.append(f"2019 剔除后经营现金流 {adj[0]} ≠ 2019 年报 MD&A 1,997,247,063.45")
    return years, rows, errs


# ---------- 控股股东持股与质押 ----------
GROUP_TOTAL = 271_404_022      # 古井集团持股（含转融通出借未还），2012-2025 年报
HOLD_EXCEPT = {2014: "年报期末持股 271,354,022 股，较其余年份少 50,000 股，年报未说明原因"}


def holder():
    errs, out = [], {}
    shares = load_row("资产负债表.csv", "股本")
    for y in range(2012, 2026):
        t = text_of(y)
        flat = re.sub(r"[ \t]+", " ", t)
        m = re.search(r"安徽古井集团有限责任公司 ([\d,]+) 人民币普通股", flat)
        if not m:
            errs.append(f"{y} 前十名无限售条件股东表找不到古井集团")
            continue
        hold = num(m.group(1) + ".00")
        # 前十名股东表：古井集团行（名称折行），取「质押」后的股数与持股比例
        lines = t.splitlines()
        idx = [i for i, ln in enumerate(lines) if "国有法人" in ln and any(
            "古井集团" in lines[k] or "安徽古井集团有" in lines[k] for k in range(max(0, i - 2), min(len(lines), i + 3)))]
        pledge, pct = None, None
        for i in idx:
            win = " ".join(lines[max(0, i - 2):i + 3])
            mp = re.search(r"质押\s+([\d,]{6,})", win)
            mq = re.search(r"(\d{2}\.\d{2})%", lines[i])
            if mp and mq:
                pledge, pct = num(mp.group(1) + ".00"), float(mq.group(1))
                break
        if pledge is None:
            errs.append(f"{y} 前十名股东表找不到古井集团质押 / 持股比例")
            continue
        ml = re.search(r"尚余\s*([\d,]+)\s*股出借未还", flat)
        lent = num(ml.group(1) + ".00") if ml else 0.0
        if abs(hold / shares[y] * 100 - pct) > 0.006:
            errs.append(f"{y} 持股 {hold} ÷ 股本 {shares[y]} 与年报比例 {pct}% 不符")
        if y not in HOLD_EXCEPT and abs(hold + lent - GROUP_TOTAL) > 0.5:
            errs.append(f"{y} 持股 {hold} + 出借未还 {lent} ≠ {GROUP_TOTAL}")
        out[y] = (hold, pct, pledge, lent)
    years = list(range(2012, 2026))
    rows = [
        ["期末持股数(股)·前十名无限售条件股东表"] + [out[y][0] if y in out else None for y in years],
        ["持股比例(%)·年报"] + [out[y][1] if y in out else None for y in years],
        ["质押股数(股)"] + [out[y][2] if y in out else None for y in years],
        ["质押÷(持股数+出借未还)"] + [out[y][2] / (out[y][0] + out[y][3]) if y in out else None for y in years],
        ["转融通出借未还(股)"] + [out[y][3] if y in out else None for y in years],
        ["持股数+出借未还(股)"] + [out[y][0] + out[y][3] if y in out else None for y in years],
    ]
    return years, rows, errs


def fmt(v, nd=2):
    if v is None:
        return ""
    return f"{v:.{nd}f}"


def main():
    check = "--check" in sys.argv
    drows, e1 = dividends()
    irows, e2 = inventory()
    ryears, rrows, e3 = restricted()
    hyears, hrows, e4 = holder()
    for e in e1 + e2 + e3 + e4:
        print("  ❌", e)
    if e1 or e2 or e3 or e4:
        sys.exit("❌ 校验未通过，不写出")
    print(f"分红：{sum(1 for r in drows if r[0].startswith('宣派'))} 行（2001-2026），三年表重叠年份一致、2024/2025 全年占比反算一致；"
          f"存货：2015-2025 账面价值合计 = 资产负债表存货（逐年）；"
          f"受限存款：2019-2025 相邻年报本期 / 上期列一致，2019 剔除后经营现金流 = 2019 年报 MD&A 原文；"
          f"控股股东：2012-2025 持股 ÷ 股本 = 年报比例，持股 + 转融通出借未还 = {GROUP_TOTAL:,}（例外 {sorted(HOLD_EXCEPT)}）")
    if check:
        return
    with open(os.path.join(HERE, "控股股东持股.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["# 古井贡B 控股股东安徽古井集团有限责任公司持股与质押（年报前十名股东表 / 前十名无限售条件股东表 / 转融通出借说明）；"
                    "2014 例外：" + HOLD_EXCEPT[2014]])
        w.writerow(["科目"] + [str(y) for y in hyears])
        for r in hrows:
            nd = 4 if r[0].startswith("质押÷") else (2 if "比例" in r[0] else 0)
            w.writerow([r[0]] + [fmt(v, nd) for v in r[1:]])
    with open(os.path.join(HERE, "经营现金流调整.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["# 古井贡B 经营现金流中的受限存款（年报附注「收到 / 支付的其他与经营活动有关的现金」）；"
                    "2019 取 2020 年报上期列；剔除后口径与 2019 年报 MD&A 一致"])
        w.writerow(["科目"] + [str(y) for y in ryears])
        for r in rrows:
            nd = 4 if r[0] == "剔除后现金含量" else 2
            w.writerow([r[0]] + [fmt(v, nd) for v in r[1:]])
    with open(os.path.join(HERE, "分红与融资.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["# 古井贡B 分红（宣派口径·按分红所属年度）与股权融资台账；金额单位 元；现金流已付口径见 现金流量表.csv「分配股利、利润或偿付利息支付的现金」"])
        w.writerow(["# 占归母比例 = 现金分红 ÷ 利润表.csv 归母净利润（重述口径；三年表所载当年口径与之不同的年份见 README）；1996-2000 年度年报实证不可得，未列"])
        w.writerow(["类别", "年度", "方案/事项", "金额(元)", "当年归母净利润(元)", "占归母比例", "来源"])
        for cat, fy, plan, amt, p, src in drows:
            ratio = "" if (p is None or p <= 0 or amt is None) else f"{amt / p:.4f}"
            w.writerow([cat, fy, plan, fmt(amt), fmt(p), ratio, src])
        for cat, fy, plan, amt, src in EQUITY:
            w.writerow([cat, fy, plan, fmt(amt), "", "", src])
    with open(os.path.join(HERE, "存货构成.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["# 古井贡B 存货构成（年报附注「存货分类」期末数）；2015-2018 年报称「产成品」，并入库存商品行；吨数取 产销量.csv（2020 起披露）"])
        w.writerow(["科目"] + [str(y) for y in range(2015, 2026)])
        for r in irows:
            w.writerow([r[0]] + [fmt(v) for v in r[1:]])
    print("  写出 分红与融资.csv、存货构成.csv、经营现金流调整.csv、控股股东持股.csv")


if __name__ == "__main__":
    main()
