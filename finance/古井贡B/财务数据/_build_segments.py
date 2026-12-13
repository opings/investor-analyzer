# -*- coding: utf-8 -*-
"""古井贡B(000596) 分部营收 / 产销量 / 经销商 → CSV（三重勾稽不过不写出）

来源：report/古井贡B/古井贡B-<年>.pdf 第三节「管理层讨论与分析」（pdftotext -layout 文本层）。
取数纪律（财报阅读规则「期间/时点口径约定」硬规则 1、2）：
  - 每年一律取**当年年报的当年数**；年报里的上年比较数只用来交叉核验，不回填、不用同比 % 反推。
  - 三重勾稽：分产品和、分地区和、分渠道和都要对上利润表营业收入（差异 <3%）；系列和对白酒业务。

覆盖（按年报实际披露）：
  - 分产品（白酒/酒店/其他）2012-2025；2012-2014 为「主营业务收入」口径，2015 起为「营业收入」口径
  - 分地区：2012-2014 国内/国际；2015 起华北/华中/华南/国际
  - 分渠道（线上/线下）、按系列（年份原浆/古井贡酒/黄鹤楼(及其他)）、区域经销商数、
    分系列产销存、成品酒/半成品酒库存、成品酒产能：2020-2025（白酒行业专项披露）
  - 白酒合计产销存（吨）：2015-2019（「实物销售收入」表）
  2001-2011 年报分部表版式各异，待补（README 记账）。

用法：python3 _build_segments.py [--check]
"""
import csv
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
REPORT = os.path.join(ROOT, "report", "古井贡B")
PDFTOTEXT = shutil.which("pdftotext") or "/opt/homebrew/bin/pdftotext"
YEARS = list(range(2012, 2026))
AMT = r"(-?[\d,]+\.\d{2})"
PCT = r"(-?[\d.]+)%"

PRODUCT = {"白酒业务": "白酒", "白酒产品": "白酒", "白酒": "白酒", "酒店业务": "酒店", "酒店收入": "酒店", "其他": "其他"}
REGION = {"华北": "华北", "华中": "华中", "华南": "华南", "国际": "国际", "国内": "国内"}
CHANNEL = {"线上": "线上", "线下": "线下"}
SERIES = {"年份原浆": "年份原浆", "古井贡酒": "古井贡酒", "黄鹤楼": "黄鹤楼(及其他)", "黄鹤楼及其他": "黄鹤楼(及其他)"}


def layout_text(year):
    pdf = os.path.join(REPORT, f"古井贡B-{year}.pdf")
    fd, tmp = tempfile.mkstemp(suffix=".txt")
    os.close(fd)
    try:
        subprocess.run([PDFTOTEXT, "-layout", pdf, tmp], check=True)
        with open(tmp, encoding="utf-8", errors="replace") as f:
            return f.read()
    finally:
        os.remove(tmp)


def section(text, start, ends):
    i = text.find(start)
    if i < 0:
        return None
    j = min([k for k in (text.find(e, i + len(start)) for e in ends) if k > 0] or [len(text)])
    return text[i:j]


def num(s):
    return float(s.replace(",", ""))


def parse_year(y):
    t = layout_text(y)
    out = {"收入": {}, "成本": {}, "上年收入": {}, "经销商": {}, "产销": {}, "库存": {}, "产能": {}}
    # ① 分产品/分地区/分渠道
    s = section(t, "营业收入构成", ["占公司营业收入或营业利润 10%", "占公司营业收入或营业利润10%"])
    if s:  # 2015 起：本年金额 占比 上年金额 占比 同比
        out["口径"] = "营业收入"
        for ln in s.splitlines():
            m = re.match(rf"^\s*(\S+)\s+{AMT}\s+{PCT}\s+{AMT}\s+{PCT}", ln)
            if not m:
                continue
            lab = m.group(1)
            for grp, d in (("产品", PRODUCT), ("地区", REGION), ("渠道", CHANNEL)):
                if lab in d:
                    out["收入"][f"分{grp}·{d[lab]}"] = num(m.group(2))
                    out["上年收入"][f"分{grp}·{d[lab]}"] = num(m.group(4))
            if lab == "营业收入合计":
                out["收入"]["合计"] = num(m.group(2))
    else:  # 2012-2014：主营业务收入 主营业务成本 毛利率
        s = section(t, "主营业务构成", ["公司主营业务数据统计口径", "四、资产、负债状况分析", "资产、负债状况分析"])
        out["口径"] = "主营业务收入"
        for ln in (s or "").splitlines():
            m = re.match(rf"^\s*(\S+)\s+{AMT}\s+{AMT}\s+{PCT}", ln)
            if not m:
                continue
            lab = m.group(1)
            for grp, d in (("产品", PRODUCT), ("地区", REGION)):
                if lab in d:
                    out["收入"][f"分{grp}·{d[lab]}"] = num(m.group(2))
                    out["成本"][f"分{grp}·{d[lab]}"] = num(m.group(3))
    # ② 按渠道/按系列（含成本）
    s = section(t, "按销售渠道分类和产品类别", ["按照区域分类经销商数量"])
    for ln in (s or "").splitlines():
        m = re.match(rf"^\s*(\S+)\s+{AMT}\s+{AMT}\s+{PCT}", ln)
        if not m:
            continue
        lab = m.group(1)
        if lab in SERIES:
            out["收入"][f"系列·{SERIES[lab]}"] = num(m.group(2))
            out["成本"][f"系列·{SERIES[lab]}"] = num(m.group(3))
        elif lab in CHANNEL:
            # 2020 年报营业收入构成表未列销售模式 → 渠道收入取自本表；2021 起两表都有，以营业收入构成为准
            out["收入"].setdefault(f"分渠道·{CHANNEL[lab]}", num(m.group(2)))
            out["成本"][f"分渠道·{CHANNEL[lab]}"] = num(m.group(3))
    # ③ 经销商
    s = section(t, "按照区域分类经销商数量", ["结算方式", "门店销售终端"])
    if s:
        head = s[:400].replace(" ", "")
        # 两种表头：2020-2022「增加数量 减少数量 期末数量」；2023 起「期末数量 报告期内增减数量」
        order = ["增加", "减少", "期末"] if ("增加数量" in head and "减少数量" in head) else ["期末", "增减"]
        for ln in s.splitlines():
            m = re.match(r"^\s*(华北|华南|华中|国际|合计)\s+([-\d,]+)\s+([-\d,]+)(?:\s+([-\d,]+))?\s*$", ln)
            if not m:
                continue
            vals = [int(v.replace(",", "")) for v in m.groups()[1:] if v is not None]
            rec = dict(zip(order, vals))
            out["经销商"][m.group(1)] = rec
    # ④ 产销存
    s = section(t, "报告期主要产品分生产量、销售量、库存量", ["期末成品酒", "主要产品产能"])
    if s:
        for ln in s.splitlines():
            m = re.match(r"^\s*(年份原浆|古井贡酒|黄鹤楼及其他|黄鹤楼|其他)\s+([\d,]+\.\d+)\s+([\d,]+\.\d+)\s+([\d,]+\.\d+)", ln)
            if m:
                lab = SERIES.get(m.group(1), m.group(1))
                out["产销"][lab] = {"生产量": num(m.group(2)), "销售量": num(m.group(3)), "库存量": num(m.group(4))}
    else:
        s = section(t, "公司实物销售收入是否大于劳务收入", ["相关数据同比发生变动", "公司已签订的重大销售合同"])
        for ln in (s or "").splitlines():
            # 单位有的印在行里（「吨」），2012-2013 印在表头（「2012 年（吨）」）
            m = re.search(r"(销售量|生产量|库存量)\s+(?:(吨|千升)\s+)?([\d,]+\.\d+)\s+([\d,]+\.\d+)", ln)
            if m:
                out["产销"].setdefault("白酒合计", {})[m.group(1)] = num(m.group(3))
                out["产销单位"] = m.group(2) or ("吨" if "（吨）" in s else "?")
    s = section(t, "期末成品酒、半成品酒库存量", ["主要产品产能", "3、"])
    for ln in (s or "").splitlines():
        m = re.match(r"^\s*(成品酒|半成品酒（含基酒）|半成品酒)\s+([\d,]+\.\d+)\s*$", ln)
        if m:
            out["库存"]["成品酒" if m.group(1) == "成品酒" else "半成品酒(含基酒)"] = num(m.group(2))
    s = section(t, "主要产品产能情况", ["产能利用", "4、", "（4）"])
    for ln in (s or "").splitlines():
        m = re.match(r"^\s*成品酒\s+([\d,]+(?:\.\d+)?)\s+([\d,]+(?:\.\d+)?)\s+([\d,]+(?:\.\d+)?)\s*$", ln)
        if m:
            out["产能"] = {"设计产能": num(m.group(1)), "实际产能": num(m.group(2)), "在建产能": num(m.group(3))}
    return out


def parse_plan(report_year):
    """年报「（三）下一年度公司经营计划 / 营业收入计划」：数字目标（亿元）或定性表述。"""
    t = layout_text(report_year)
    nxt = report_year + 1
    m = re.search(rf"{nxt}\s*年(?:度公司经营计划|度公司营业收入计划)\s*\n(.{{0,400}})", t, re.S)
    if not m:
        return None
    body = re.sub(r"\s+", "", m.group(1))
    body = body.split("（四）")[0].split("4、")[0]
    rev = re.search(r"计划实现营业收入([\d.]+)亿元", body)
    prof = re.search(r"计划实现利润总额([\d.]+)亿元", body)
    return {"营收": float(rev.group(1)) if rev else None, "利润总额": float(prof.group(1)) if prof else None,
            "原文": body[:80]}


def load_rows(name, keys):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        rows = list(csv.reader(f))
    hdr = next(r for r in rows if r and r[0] == "科目")
    ys = [int(x) for x in hdr[1:]]
    out = {}
    for k in keys:
        r = next(r for r in rows if r and r[0] == k)
        out[k] = {y: (float(v) if v else None) for y, v in zip(ys, r[1:])}
    return out


def load_revenue():
    """利润表营业收入（本目录 利润表.csv）。"""
    with open(os.path.join(HERE, "利润表.csv"), encoding="utf-8") as f:
        rows = list(csv.reader(f))
    hdr = next(r for r in rows if r and r[0] == "科目")
    ys = [int(x) for x in hdr[1:]]
    rev = next(r for r in rows if r and r[0] == "营业收入")
    return {y: (float(v) if v else None) for y, v in zip(ys, rev[1:])}


def main():
    check_only = "--check" in sys.argv
    data = {y: parse_year(y) for y in YEARS}
    rev = load_revenue()
    errors, notes = [], []
    for y in YEARS:
        d = data[y]
        base = rev[y]
        for grp in ("产品", "地区", "渠道"):
            parts = {k: v for k, v in d["收入"].items() if k.startswith(f"分{grp}·")}
            if not parts:
                continue
            s = sum(parts.values())
            gap = (s - base) / base
            tag = f"{y} 分{grp}和 {s:,.2f} vs 营业收入 {base:,.2f}（{gap:+.2%}，口径 {d['口径']}）"
            (errors if abs(gap) >= 0.03 else notes).append(tag)
        if d.get("产销单位") not in (None, "吨"):
            errors.append(f"{y} 产销量单位为「{d['产销单位']}」，不是吨，不能与他年同列")
        ser = {k: v for k, v in d["收入"].items() if k.startswith("系列·")}
        if ser:
            liquor = d["收入"].get("分产品·白酒")
            notes.append(f"{y} 系列和 {sum(ser.values()):,.2f} vs 白酒业务 {liquor:,.2f}（{sum(ser.values()) / liquor - 1:+.2%}）")
        # 上年比较数 vs 上一份年报当年数（只核验，不回填）
        if y - 1 in data:
            for k, v in d["上年收入"].items():
                prev = data[y - 1]["收入"].get(k)
                if prev is not None and abs(prev - v) > 0.005:
                    notes.append(f"{y} 年报上年比较数 {k} {v:,.2f} ≠ {y - 1} 年报当年数 {prev:,.2f}")
    print("分部勾稽：")
    for n in notes:
        print("  ·", n)
    for e in errors:
        print("  ❌", e)
    if errors:
        print("❌ 三重勾稽未通过（差异 ≥3%），不写出")
        sys.exit(1)
    if check_only:
        return
    # 分部营收.csv
    keys = []
    for y in YEARS:
        for k in list(data[y]["收入"]) + [f"{k}·营业成本" for k in data[y]["成本"]]:
            if k != "合计" and k not in keys:
                keys.append(k)
    order = ["分产品·白酒", "分产品·酒店", "分产品·其他", "分地区·华北", "分地区·华中", "分地区·华南", "分地区·国际",
             "分地区·国内", "分渠道·线上", "分渠道·线下", "系列·年份原浆", "系列·古井贡酒", "系列·黄鹤楼(及其他)"]
    rows = []
    for k in order:
        if k in keys:
            rows.append((f"{k}·营业收入", [data[y]["收入"].get(k) for y in YEARS]))
    for k in order:
        if f"{k}·营业成本" in keys:
            rows.append((f"{k}·营业成本", [data[y]["成本"].get(k) for y in YEARS]))
    rows.append(("口径(1=营业收入 0=主营业务收入)", [1.0 if data[y]["口径"] == "营业收入" else 0.0 for y in YEARS]))
    write("分部营收.csv", rows, "# 单位: 人民币元; 取当年年报当年数(不用后一年反推); 系列表 2020 为「黄鹤楼」, 2021 起为「黄鹤楼及其他」口径(见 README)")
    # 产销量.csv
    prow = []
    for lab in ("白酒合计", "年份原浆", "古井贡酒", "黄鹤楼(及其他)", "其他"):
        for item in ("生产量", "销售量", "库存量"):
            vs = [data[y]["产销"].get(lab, {}).get(item) for y in YEARS]
            if any(v is not None for v in vs):
                prow.append((f"{lab}·{item}(吨)", vs))
    for lab in ("成品酒", "半成品酒(含基酒)"):
        vs = [data[y]["库存"].get(lab) for y in YEARS]
        if any(v is not None for v in vs):
            prow.append((f"期末{lab}库存(吨)", vs))
    for item in ("设计产能", "实际产能", "在建产能"):
        vs = [data[y]["产能"].get(item) if data[y]["产能"] else None for y in YEARS]
        if any(v is not None for v in vs):
            prow.append((f"成品酒{item}(吨)", vs))
    write("产销量.csv", prow, "# 单位: 吨(年报原印); 2015-2019 为白酒合计口径, 2020 起分系列(2020「黄鹤楼」与「其他」分列, 2021 起「黄鹤楼及其他」)")
    # 经销商.csv
    drow = []
    for reg in ("华北", "华中", "华南", "国际", "合计"):
        vs = [data[y]["经销商"].get(reg, {}).get("期末") for y in YEARS]
        if any(v is not None for v in vs):
            drow.append((f"{reg}·期末经销商数(家)", vs))
    write("经销商.csv", drow, "# 单位: 家; 年报「按照区域分类经销商数量」期末数; 2020 起披露")
    # 经营目标.csv：Y 年目标取自 Y-1 年报；实际取本目录利润表
    plan_years = list(range(2015, 2027))
    plans = {y: parse_plan(y - 1) for y in plan_years}
    act = load_rows("利润表.csv", ["营业收入", "利润总额"])
    print("经营计划原文：")
    for y in plan_years:
        p = plans[y]
        print(f"  {y}（{y - 1} 年报）: {p['原文'] if p else '未找到'}")
    trow = [
        ("计划营业收入(亿元)", [plans[y]["营收"] if plans[y] else None for y in plan_years]),
        ("实际营业收入(亿元)", [None if act["营业收入"].get(y) is None else act["营业收入"][y] / 1e8 for y in plan_years]),
        ("计划利润总额(亿元)", [plans[y]["利润总额"] if plans[y] else None for y in plan_years]),
        ("实际利润总额(亿元)", [None if act["利润总额"].get(y) is None else act["利润总额"][y] / 1e8 for y in plan_years]),
        ("给出数字目标(1=是 0=仅定性)", [1.0 if (plans[y] and plans[y]["营收"]) else 0.0 for y in plan_years]),
    ]
    write("经营目标.csv", trow, "# 单位: 亿元; Y 年目标取自 Y-1 年报「经营计划」; 实际取本目录利润表.csv; 定性表述原文见 README",
          years=plan_years)


def write(name, rows, note, years=None):
    years = years or YEARS
    with open(os.path.join(HERE, name), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow([note])
        w.writerow(["科目"] + [str(y) for y in years])
        for k, vs in rows:
            w.writerow([k] + ["" if v is None else (f"{v:.2f}" if abs(v - round(v)) > 1e-9 else f"{v:.0f}") for v in vs])
    print(f"  写出 {name}：{len(rows)} 行 × {len(years)} 年")


if __name__ == "__main__":
    main()
