# -*- coding: utf-8 -*-
"""古井贡B 上市前主要数据（1993-1995）← report/古井贡B/古井贡B-招股说明书-概要.html

来源：1996-08-28 巨潮《安徽古井贡酒股份有限公司招股说明书(概要)》第十四节「财务会计资料」
（中华会计师事务所审计，按《股份制试点企业会计制度》调整）。巨潮只存概要（网页版），全文实证不可得。
网页是当年转录稿，有几处明显错字，按下表订正；每处订正都由同年恒等式验证（校验不过不写出）：
  「Z48,480,953」→ 248,480,953（1994 营业成本）
  「2,378.202」  → 2,378,202  （1995 长期负债；同表 1994/1996 同值）
1996 年 1-5 月为中期、两表数字互相矛盾（营收 637,127,019 vs 637,117,019 等），不收。
用法：python3 _build_pre_ipo.py
"""
import csv
import html
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SRC = os.path.join(ROOT, "report", "古井贡B", "古井贡B-招股说明书-概要.html")
YEARS = [1995, 1994, 1993]          # 表内列序（1996-05-31 列先剔掉）
FIX = {"Z48,480,953": "248,480,953", "2,378.202": "2,378,202"}
IS_ITEMS = ["主营业务收入", "减：营业成本", "销售费用", "管理费用", "财务费用", "营业税金及附加", "主营业务利润",
            "加：其他业务利润", "营业利润", "加：投资收益", "营业外收入", "减：营业外支出", "利润总额", "减：所得税", "净利润"]
BS_ITEMS = ["流动资产", "长期投资", "固定资产", "无形资产", "资产总计", "流动负债", "长期负债", "负债总计", "股东权益"]


def text():
    raw = open(SRC, "rb").read().decode("gb18030")
    t = re.sub(r"(?s)<[^>]+>", " ", raw)
    t = html.unescape(t)
    for a, b in FIX.items():
        t = t.replace(a, b)
    return t


def parse_num(tok):
    if tok in ("──", "－－", "--", "—"):
        return 0.0
    neg = tok.startswith("(")
    v = float(tok.strip("()").replace(",", ""))
    return -v if neg else v


def grab(block, item):
    m = re.search(re.escape(item) + r"\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)", block)
    if not m:
        raise SystemExit(f"找不到「{item}」")
    return dict(zip(YEARS, [parse_num(x) for x in m.groups()[1:]]))   # 跳过 1996-05 列


def main():
    t = text()
    bs_block = t[t.find("1.资产负债表主要数据"):t.find("2、利润表主要数据")]
    is_block = t[t.find("2、利润表主要数据"):t.find("3、主要财务指标")]
    IS = {k: grab(is_block, k) for k in IS_ITEMS}
    BS = {k: grab(bs_block, k) for k in BS_ITEMS}
    errs = []
    for y in YEARS:
        g = lambda k: IS[k][y]  # noqa: E731
        b = lambda k: BS[k][y]  # noqa: E731
        checks = [
            ("主营业务利润=收入-成本-销售-管理-财务-税金",
             g("主营业务收入") - g("减：营业成本") - g("销售费用") - g("管理费用") - g("财务费用") - g("营业税金及附加"),
             g("主营业务利润")),
            ("营业利润=主营业务利润+其他业务利润", g("主营业务利润") + g("加：其他业务利润"), g("营业利润")),
            ("利润总额=营业利润+投资收益+营业外收支", g("营业利润") + g("加：投资收益") + g("营业外收入") - g("减：营业外支出"),
             g("利润总额")),
            ("净利润=利润总额-所得税", g("利润总额") - g("减：所得税"), g("净利润")),
            ("资产总计=各资产项", b("流动资产") + b("长期投资") + b("固定资产") + b("无形资产"), b("资产总计")),
            ("负债总计=流动+长期", b("流动负债") + b("长期负债"), b("负债总计")),
            ("资产=负债+股东权益", b("负债总计") + b("股东权益"), b("资产总计")),
        ]
        for name, lhs, rhs in checks:
            ok = abs(lhs - rhs) < 0.5
            print(f"  {y} {name}: {lhs:,.0f} vs {rhs:,.0f} {'✓' if ok else '❌'}")
            if not ok:
                errs.append((y, name))
    if errs:
        raise SystemExit("❌ 勾稽未通过，不写出")
    out = os.path.join(HERE, "上市前主要数据.csv")
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["# 单位: 人民币元; 来源: 1996 招股说明书(概要)·中华会计师事务所审计·股份制试点企业会计制度调整;"
                    " 财务费用负数=净收入; 2 处转录错字已订正并经勾稽验证(见 _build_pre_ipo.py)"])
        w.writerow(["科目", "1993", "1994", "1995"])
        for k in IS_ITEMS + BS_ITEMS:
            d = IS.get(k) or BS.get(k)
            w.writerow([k] + [f"{d[y]:.0f}" for y in (1993, 1994, 1995)])
    print(f"写出 上市前主要数据.csv：{len(IS_ITEMS) + len(BS_ITEMS)} 行 × 3 年")


if __name__ == "__main__":
    main()
