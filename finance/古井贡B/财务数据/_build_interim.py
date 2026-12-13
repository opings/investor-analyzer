# -*- coding: utf-8 -*-
"""古井贡B 2026 中期财务档案 → 中期财务.csv（校验不过不写出）

来源：report/古井贡B/古井贡B-2026-Q1.pdf / 2026-H1.pdf / 2026-Q3.pdf（巨潮原件）
      → _extract_from_pdf.py（INTERIM 配置，词坐标分列）→ _extract_json/gujing_extract_2026-*.json
      扣非取各报告「主要会计数据」；2025 各季扣非取 2025 年报「分季度主要财务指标」。

列：2025-Q1 / 2025-Q2派生 / 2025-H1 / 2025-Q3派生 / 2025-前三季 / 2026-Q1 / 2026-Q2派生 / 2026-H1 / 2026-Q3派生 / 2026-前三季
  - 流量科目：2025 各列取 2026 各期报告的「上年同期」列；Q2派生 = H1 − Q1，Q3派生 = 前三季 − H1。
  - 时点科目（资产负债表）：只填 2026 三个期末；2025 年末见年度 资产负债表.csv。

校验：
  ① 三份报告两列各自过 _build_from_pdf.py 的全套恒等式；
  ② 三份报告资产负债表「年初」列 = 年度 资产负债表.csv 的 2025 年列（逐格）；
  ③ 2025 单季（由上年同期列相减）= 2025 年报「分季度主要财务指标」（营收/归母/扣非/经营现金流）；
     2025 年 − 前三季 = 2025 年报第四季度。
用法：python3 _build_interim.py [--check]
"""
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _build_from_pdf as bfp  # noqa: E402
from _extract_from_pdf import layout_pages, REPORT, KF_NUM, parse_num  # noqa: E402

KEYS = ["2026-Q1", "2026-H1", "2026-Q3"]
COLS = ["2025-Q1", "2025-Q2派生", "2025-H1", "2025-Q3派生", "2025-前三季",
        "2026-Q1", "2026-Q2派生", "2026-H1", "2026-Q3派生", "2026-前三季"]
IS_ITEMS = ["营业收入", "营业成本", "税金及附加", "销售费用", "管理费用", "研发费用", "财务费用", "其中：利息收入",
            "其他收益", "投资收益", "公允价值变动收益", "信用减值损失", "资产减值损失", "资产处置收益", "营业利润",
            "营业外收入", "营业外支出", "利润总额", "所得税费用", "净利润", "归母净利润", "少数股东损益",
            "扣非归母净利润", "基本每股收益"]
CF_ITEMS = ["销售商品、提供劳务收到的现金", "收到其他与经营活动有关的现金", "经营活动现金流入小计",
            "购买商品、接受劳务支付的现金", "支付给职工以及为职工支付的现金", "支付的各项税费",
            "支付其他与经营活动有关的现金", "经营活动现金流出小计", "经营活动产生的现金流量净额",
            "购建固定资产、无形资产和其他长期资产支付的现金", "投资活动产生的现金流量净额",
            "分配股利、利润或偿付利息支付的现金", "筹资活动产生的现金流量净额"]
BS_ITEMS = ["货币资金", "交易性金融资产", "应收账款", "应收款项融资", "预付款项", "其他应收款", "存货", "其他流动资产",
            "流动资产合计", "长期股权投资", "固定资产", "在建工程", "无形资产", "商誉", "递延所得税资产", "资产总计",
            "短期借款", "应付票据", "应付账款", "合同负债", "应付职工薪酬", "应交税费", "其他应付款", "其他流动负债",
            "流动负债合计", "长期借款", "负债合计", "归母权益合计", "少数股东权益", "所有者权益合计"]
TABLE_OF = {**{k: "利润表" for k in IS_ITEMS}, **{k: "现金流量表" for k in CF_ITEMS},
            **{k: "资产负债表" for k in BS_ITEMS}}
NON_ADDITIVE = {"基本每股收益"}


def kf_interim(key):
    """季报/中报「主要会计数据」的扣非：Q1/H1 = [本期, 上年同期]；Q3 = [第三季度, 年初至报告期末]。"""
    pdf = os.path.join(REPORT, bfp.RAW[key]["来源"].split("/")[-1])
    pages = layout_pages(pdf, 1, 10)   # 中报的主要会计数据在第 7 页
    for pg in pages:
        lines = pg.splitlines()
        for i, ln in enumerate(lines):
            if "扣除非经常" in ln.replace(" ", "") and "每股" not in ln and "收益率" not in ln:
                nums = KF_NUM.findall(" ".join(lines[max(0, i - 1):i + 3]))
                if len(nums) >= 2:
                    return [parse_num(t) for t in nums[:2]]
    raise SystemExit(f"{key} 找不到扣非行")


def quarterly_2025():
    """2025 年报「分季度主要财务指标」→ {指标: [Q1, Q2, Q3, Q4]}。"""
    pages = layout_pages(os.path.join(REPORT, "古井贡B-2025.pdf"), 1, 14)
    text = "\f".join(pages)
    i = text.find("分季度主要财务指标")
    seg = text[i:i + 2500].splitlines()
    out = {}
    want = {"营业收入": "营业收入", "归属于上市公司股东的净利润": "归母净利润",
            "扣除非经": "扣非归母净利润", "经营活动产生的现金流量净额": "经营活动产生的现金流量净额"}
    for j, ln in enumerate(seg):
        s = ln.replace(" ", "")
        for k, name in want.items():
            if s.startswith(k) or (k == "扣除非经" and "扣除非经" in s):
                nums = KF_NUM.findall(" ".join(seg[j:j + 2]))
                if len(nums) >= 4 and name not in out:
                    out[name] = [parse_num(t) for t in nums[:4]]
    return out


MONEY = re.compile(r"-?\d{1,3}(?:,\d{3})*\.\d{2}(?![\d%])")   # 金额：两位小数且后面不跟 %（排除占比、同比列）


def h1_segments():
    """2026 中报第三节：营业收入构成（分产品 / 分地区，本期与上年同期）、按渠道 / 按系列（本期收入与成本）、
    经销商、产销存与产能。返回 {行名: {列: 值}}、单位表、错误。"""
    pdf = os.path.join(REPORT, "古井贡B-2026-H1.pdf")
    lines = "\f".join(layout_pages(pdf, 7, 14)).splitlines()
    flat = [ln.strip() for ln in lines]

    def block(a, b):
        i = next(k for k, s in enumerate(flat) if a in s)
        j = next(k for k in range(i + 1, len(flat)) if b in flat[k])
        return flat[i:j]

    out, unit, errs = {}, {}, []
    for s in block("营业收入构成", "10%以上的行业、产品或地区"):
        lab = MONEY.sub("", s).split()[0] if s else ""
        m = MONEY.findall(s)
        if len(m) == 2 and lab in ("白酒业务", "酒店业务", "其他", "华北", "华中", "华南", "国际"):
            grp = "分地区" if lab in ("华北", "华中", "华南", "国际") else "分产品"
            out[f"{grp}·{lab}·营业收入"] = {"2026-H1": parse_num(m[0]), "2025-H1": parse_num(m[1])}
    for s in block("按渠道划分", "经销商情况"):
        lab = MONEY.sub("", s).split()[0] if s else ""
        m = MONEY.findall(s)
        if len(m) == 2 and lab in ("线上", "线下", "年份原浆", "古井贡酒", "黄鹤楼及其他"):
            grp = "分渠道" if lab in ("线上", "线下") else "系列"
            out[f"{grp}·{lab}·营业收入"] = {"2026-H1": parse_num(m[0])}
            out[f"{grp}·{lab}·营业成本"] = {"2026-H1": parse_num(m[1])}
    for s in block("经销商情况", "主要结算方式"):
        parts = s.split()
        if parts and parts[0] in ("华北", "华中", "华南", "国际", "合计"):
            nums = [int(t.replace(",", "")) for t in parts[1:] if re.fullmatch(r"-?[\d,]+", t)]
            if len(nums) == 2:
                out[f"经销商·{parts[0]}(家)"] = {"2026-H1": nums[0]}
    for s in block("期末成品酒、半成品酒库存量", "核心竞争力分析"):
        parts = s.split()
        if parts and parts[0] in ("成品酒", "半成品酒"):
            nums = [t for t in parts[1:] if re.fullmatch(r"[\d,]+(?:\.\d+)?", t)]
            if len(nums) == 1:
                out[f"期末{parts[0]}库存(吨)"] = {"2026-H1": parse_num(nums[0])}
            elif len(nums) == 3:
                out["成品酒实际产能·1-6月(吨)"] = {"2026-H1": parse_num(nums[1])}
                out["成品酒设计产能·年(吨)"] = {"2026-H1": parse_num(nums[0])}
    for k in out:
        unit[k] = "家" if k.startswith("经销商") else ("吨" if "(吨)" in k else "元")
    # 校验
    def sumk(prefix, col):
        return sum(v.get(col, 0) for k, v in out.items() if k.startswith(prefix) and k.endswith("·营业收入"))
    rev26 = bfp.collect(bfp.mapped("2026-H1", "利润表"), "本年", "2026-H1", "利润表")["营业收入"]
    rev25 = bfp.collect(bfp.mapped("2026-H1", "利润表"), "上年", "2026-H1", "利润表")["营业收入"]
    for prefix in ("分地区", "分产品"):
        for col, rev in (("2026-H1", rev26), ("2025-H1", rev25)):
            if abs(sumk(prefix, col) - rev) > 0.02:
                errs.append(f"中报 {prefix}合计 {col} {sumk(prefix, col)} ≠ 营业收入 {rev}")
    if abs(sumk("分渠道", "2026-H1") - rev26) > 0.02:
        errs.append(f"中报 分渠道合计 {sumk('分渠道', '2026-H1')} ≠ 营业收入 {rev26}")
    liquor = out.get("分产品·白酒业务·营业收入", {}).get("2026-H1", 0)
    if abs(sumk("系列", "2026-H1") - liquor) > 0.02:
        errs.append(f"中报 系列合计 {sumk('系列', '2026-H1')} ≠ 白酒业务 {liquor}")
    regions = [out.get(f"经销商·{r}(家)", {}).get("2026-H1") for r in ("华北", "华中", "华南", "国际")]
    if None in regions or sum(regions) != out.get("经销商·合计(家)", {}).get("2026-H1"):
        errs.append(f"中报 经销商分区 {regions} 加总 ≠ 合计")
    need = ["分地区·华中·营业收入", "系列·年份原浆·营业收入", "期末半成品酒库存(吨)", "成品酒实际产能·1-6月(吨)"]
    errs += [f"中报 缺 {k}" for k in need if k not in out]
    return out, unit, errs


def load_annual(name, keys):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        rows = list(csv.reader(f))
    hdr = next(r for r in rows if r and r[0] == "科目")
    i25 = hdr.index("2025")
    return {r[0]: (float(r[i25]) if r[i25] else None) for r in rows if r and r[0] in keys}


def main():
    check_only = "--check" in sys.argv
    errs, notes = [], []
    for key in KEYS:
        bfp.RAW[key] = bfp.load(key)
    # ① 恒等式
    n = 0
    for key in KEYS:
        for t in bfp.TABLES:
            for per, name, lhs, rhs, ok, _exact in bfp.run_checks(key, t):
                n += 1
                if not ok:
                    errs.append(f"{key} {t} {per} {name}: 推算 {lhs} vs 报表 {rhs}")
    notes.append(f"恒等式 {n} 条")
    val = {key: {t: {per: bfp.collect(bfp.mapped(key, t), per, key, t) for per in ("本年", "上年")}
                 for t in bfp.TABLES} for key in KEYS}
    # ② 年初 = 年度表 2025 年末
    annual_bs = load_annual("资产负债表.csv", BS_ITEMS)
    for key in KEYS:
        for k in BS_ITEMS:
            a, b = val[key]["资产负债表"]["上年"].get(k), annual_bs.get(k)
            if (a is None) != (b is None) or (a is not None and abs(a - b) > bfp.TOL):
                errs.append(f"{key} 年初 {k} {a} ≠ 年度表 2025 {b}")
    # 列装配
    data = {k: {c: None for c in COLS} for k in IS_ITEMS + CF_ITEMS + BS_ITEMS}
    src = {"2025-Q1": ("2026-Q1", "上年"), "2025-H1": ("2026-H1", "上年"), "2025-前三季": ("2026-Q3", "上年"),
           "2026-Q1": ("2026-Q1", "本年"), "2026-H1": ("2026-H1", "本年"), "2026-前三季": ("2026-Q3", "本年")}
    for k in IS_ITEMS + CF_ITEMS:
        if k == "扣非归母净利润":
            continue
        for c, (key, per) in src.items():
            data[k][c] = val[key][TABLE_OF[k]][per].get(k)
    for k in BS_ITEMS:
        for c in ("2026-Q1", "2026-H1", "2026-前三季"):
            key, per = src[c]
            data[k][c] = val[key]["资产负债表"][per].get(k)
    # 扣非：2026 取各报告；2025 取 2025 年报分季度表
    q25 = quarterly_2025()
    kq1, kh1, kq3 = kf_interim("2026-Q1"), kf_interim("2026-H1"), kf_interim("2026-Q3")
    kf = data["扣非归母净利润"]
    kf["2026-Q1"], kf["2026-H1"], kf["2026-Q3派生"], kf["2026-前三季"] = kq1[0], kh1[0], kq3[0], kq3[1]
    q = q25["扣非归母净利润"]
    kf["2025-Q1"], kf["2025-H1"], kf["2025-前三季"] = q[0], q[0] + q[1], q[0] + q[1] + q[2]
    if abs(kq1[1] - q[0]) > bfp.TOL or abs(kh1[1] - (q[0] + q[1])) > bfp.TOL:
        errs.append(f"扣非上年同期 {kq1[1]}/{kh1[1]} 与 2025 年报分季度表不符")
    if abs((kh1[0] - kq1[0]) + kq3[0] - (kq3[1] - kq1[0])) > 0.02:
        errs.append("2026 扣非：H1 + Q3 单季 ≠ 前三季")
    # 派生单季
    for k in data:
        if k in NON_ADDITIVE or TABLE_OF[k] == "资产负债表":
            continue
        d = data[k]
        for y in ("2025", "2026"):
            q1, h1, q3c = d[f"{y}-Q1"], d[f"{y}-H1"], d[f"{y}-前三季"]
            if d.get(f"{y}-Q2派生") is None and q1 is not None and h1 is not None:
                d[f"{y}-Q2派生"] = h1 - q1
            if d.get(f"{y}-Q3派生") is None and h1 is not None and q3c is not None:
                d[f"{y}-Q3派生"] = q3c - h1
    # ③ 2025 单季 = 2025 年报分季度表；第四季度 = 年度 − 前三季
    annual_is = load_annual("利润表.csv", ["营业收入", "归母净利润", "扣非归母净利润"])
    annual_cf = load_annual("现金流量表.csv", ["经营活动产生的现金流量净额"])
    annual = {**annual_is, **annual_cf}
    for name, qs in q25.items():
        d = data[name]
        mine = [d["2025-Q1"], d["2025-Q2派生"], d["2025-Q3派生"], annual[name] - d["2025-前三季"]]
        for qi, (a, b) in enumerate(zip(mine, qs), start=1):
            if a is None or abs(a - b) > 0.02:
                errs.append(f"2025 Q{qi} {name}: 季报推算 {a} vs 年报分季度表 {b}")
        notes.append(f"2025 分季度 {name} 四季逐一对上 ✓" if not any(name in e for e in errs) else f"{name} ❌")
    seg, seg_unit, seg_errs = h1_segments()
    errs += seg_errs
    if not seg_errs:
        notes.append(f"中报分部 {len(seg)} 行：分地区 / 分产品（两期）、分渠道合计 = 营业收入，系列合计 = 白酒业务，经销商分区加总 = 合计 ✓")
    print("中期勾稽：", "；".join(notes))
    for e in errs:
        print("  ❌", e)
    if errs:
        sys.exit("❌ 校验未通过，不写出")
    if check_only:
        return
    unit = {k: ("元/股" if k == "基本每股收益" else "元") for k in data}
    remark = {"扣非归母净利润": "2026 取各期报告主要会计数据；2025 取 2025 年报分季度表",
              "资产减值损失": "损失为正（与年度表同口径）", "信用减值损失": "损失为正（与年度表同口径）"}
    path = os.path.join(HERE, "中期财务.csv")
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["# 古井贡B 中期财务档案 · 2026 一季报 / 中报 / 三季报（三季报 2026-10-30 披露·未经审计）· 词坐标抽取 + 勾稽校验"])
        w.writerow(["# 流量科目 Q2派生 = H1 − Q1、Q3派生 = 前三季 − H1；时点科目只填 2026 三个期末；2025 年末见 资产负债表.csv"])
        w.writerow(["项目", "单位"] + COLS + ["备注"])
        for k in IS_ITEMS + CF_ITEMS + BS_ITEMS:
            row = [k, unit[k]]
            for c in COLS:
                v = data[k][c]
                row.append("" if v is None else bfp.fmt(v))
            row.append(remark.get(k, ""))
            w.writerow(row)
        for k, vals in seg.items():
            row = [k, seg_unit[k]]
            for c in COLS:
                v = vals.get(c)
                row.append("" if v is None else (str(v) if isinstance(v, int) else bfp.fmt(v)))
            row.append("2026 中报第三节（1-6 月实际，非年化）" if "实际产能" in k else "2026 中报第三节")
            w.writerow(row)
    print(f"  写出 中期财务.csv：{len(data) + len(seg)} 行 × {len(COLS)} 列")


if __name__ == "__main__":
    main()
