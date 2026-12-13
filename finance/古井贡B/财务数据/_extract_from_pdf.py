# -*- coding: utf-8 -*-
"""古井贡B(000596) 年报合并三表抽取 → _extract_json/gujing_extract_<年报年份>.json

做法（不经人工转录）：
  pdftotext -tsv 取每个词在页面上的坐标 → 按纵坐标拼成行 → 按数字右边缘聚类分列
  → 按 CONFIG 里登记的列含义，只取「合并本年 / 合并上年」两列，逐行原样写出。

本脚本只搬运报表原印数字（含原印正负号），不做勾稽、不换算口径；
勾稽、符号归一、双源交叉核验都在 _build_from_pdf.py。

用法：
  python3 _extract_from_pdf.py              # 全部年报
  python3 _extract_from_pdf.py 2007 2025    # 指定年报年份
  python3 _extract_from_pdf.py 2007 --dump  # 同时打印逐行结果，供人工抽查
源档：report/古井贡B/古井贡B-<年>.pdf（本地档柜，不入 git，见 report/README.md）
依赖：poppler 的 pdftotext（需支持 -tsv）
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
REPORT = os.path.join(ROOT, "report", "古井贡B")
OUT = os.path.join(HERE, "_extract_json")
PDFTOTEXT = shutil.which("pdftotext") or "/opt/homebrew/bin/pdftotext"

# 列代号：C0=合并本年 C1=合并上年 P0=母公司本年 P1=母公司上年（按页面从左到右登记）
OLD4_PC = ["P0", "C0", "P1", "C1"]   # 2001：本公司/本集团 × 本年/上年
OLD4_CC = ["C0", "C1", "P0", "P1"]   # 2002-2006：合并本年、合并上年、公司本年、公司上年
OLD2 = ["C0", "P0"]                  # 无上年比较列的老式现金流量表：合并、公司
NEW4 = ["C0", "P0", "C1", "P1"]      # 2007-2011：本期(合并、母公司)、上期(合并、母公司)
NEW2 = ["C0", "C1"]                  # 2012 起合并报表单列成表

# 年报年份 → 文件 + 三表 (起页, 止页, 起始标题, 截止标题, 列登记)
# 起始标题按「去掉编号后以此开头」匹配；截止标题按「行内包含」匹配，命中行不计入。
CONFIG = {
    2001: {"file": "古井贡B-2001.pdf",
           "BS": (45, 47, "资产负债表", "资产减值准备明细表", OLD4_PC),
           "IS": (47, 48, "利润表", "利润分配表", OLD4_PC),
           "CF": (48, 50, "现金流量表", "补充资料", OLD4_PC)},
    2002: {"file": "古井贡B-2002.pdf",
           "BS": (42, 44, "资产负债表", "利润表及利润分配表", OLD4_CC),
           "IS": (44, 45, "利润表及利润分配表", "年初未分配利润", OLD4_CC),
           "CF": (45, 47, "现金流量表", "补充资料", OLD2)},
    2003: {"file": "古井贡B-2003.pdf",
           "BS": (57, 59, "资产负债表", "利润表及利润分配表", OLD4_CC),
           "IS": (59, 61, "利润表及利润分配表", "年初未分配利润", OLD4_CC),
           "CF": (61, 63, "现金流量表", "补充资料", OLD4_CC)},
    2004: {"file": "古井贡B-2004.pdf",
           "BS": (27, 29, "资产负债表", "利润及利润分配表", OLD4_CC),
           "IS": (29, 30, "利润及利润分配表", "年初未分配利润", OLD4_CC),
           "CF": (30, 32, "现金流量表", "补充资料", OLD4_CC)},
    2005: {"file": "古井贡B-2005.pdf",
           "BS": (31, 33, "资产负债表", "利润表", OLD4_CC),
           "IS": (33, 35, "利润表", "年初未分配利润", OLD4_CC),
           "CF": (35, 37, "现金流量表", "补充资料", OLD2)},
    2006: {"file": "古井贡B-2006.pdf",
           "BS": (32, 34, "资产负债表", "利润表", OLD4_CC),
           "IS": (34, 36, "利润表", "出售、处置部门", OLD4_CC),   # 净利润后紧接利润表补充资料
           "CF": (36, 38, "现金流量表", "补充资料", OLD2)},
    2007: {"file": "古井贡B-2007.pdf",
           "BS": (37, 39, "资产负债表", "利润表", NEW4),
           "IS": (39, 40, "利润表", "现金流量表", NEW4),
           "CF": (40, 43, "现金流量表", "权益变动表", NEW4)},
    2008: {"file": "古井贡B-2008.pdf",
           "BS": (42, 44, "资产负债表", "利润表", NEW4),
           "IS": (44, 45, "利润表", "现金流量表", NEW4),
           "CF": (45, 48, "现金流量表", "权益变动表", NEW4)},
    2009: {"file": "古井贡B-2009.pdf",
           "BS": (37, 39, "资产负债表", "利润表", NEW4),
           "IS": (39, 40, "利润表", "现金流量表", NEW4),
           "CF": (40, 43, "现金流量表", "权益变动表", NEW4)},
    2010: {"file": "古井贡B-2010-补充后.pdf",
           "BS": (39, 42, "资产负债表", "利润表", NEW4),
           "IS": (42, 44, "利润表", "现金流量表", NEW4),
           "CF": (44, 47, "现金流量表", "权益变动表", NEW4)},
    2011: {"file": "古井贡B-2011.pdf",
           "BS": (44, 46, "资产负债表", "利润表", NEW4),
           "IS": (46, 47, "利润表", "现金流量表", NEW4),
           "CF": (47, 50, "现金流量表", "权益变动表", NEW4)},
}
# 2012 起：合并报表单列成表（起页=合并表，止页=母公司同名表所在页）
for _y, _bs, _bsm, _is, _ism, _cf, _cfm in [
        (2012, 44, 47, 49, 51, 52, 54), (2013, 45, 47, 49, 51, 52, 54),
        (2014, 49, 52, 54, 56, 58, 60), (2015, 49, 53, 55, 57, 59, 61),
        (2016, 51, 54, 56, 58, 60, 62), (2017, 57, 60, 62, 65, 66, 68),
        (2018, 54, 57, 59, 61, 63, 65), (2019, 57, 60, 63, 66, 68, 70),
        (2020, 63, 66, 68, 71, 73, 75), (2021, 68, 71, 73, 76, 78, 80),
        (2022, 69, 71, 73, 75, 77, 79), (2023, 70, 72, 74, 76, 78, 80),
        (2024, 66, 68, 70, 73, 74, 76), (2025, 56, 58, 60, 63, 64, 66)]:
    CONFIG[_y] = {"file": f"古井贡B-{_y}.pdf",
                  "BS": (_bs, _bsm, "合并资产负债表", "母公司资产负债表", NEW2),
                  "IS": (_is, _ism, "合并利润表", "母公司利润表", NEW2),
                  "CF": (_cf, _cfm, "合并现金流量表", "母公司现金流量表", NEW2)}
# 2010 年报原版（2011-03-26）另抽一份，与补充后版本（2011-06-02）对照
EXTRA = {"2010-原版": dict(CONFIG[2010], file="古井贡B-2010.pdf")}
# 当年中期报告（只取最新一年；往年季报/中报不下，见 report/README.md 与「只下年报」约定）
# 列含义：资产负债表 = 期末 / 年初（上年末）；利润表、现金流量表 = 本期累计 / 上年同期累计
_END_Q = "首次执行新会计准则"
INTERIM = {
    "2026-Q1": {"file": "古井贡B-2026-Q1.pdf",
                "BS": (6, 8, "合并资产负债表", "合并利润表", NEW2),
                "IS": (8, 10, "合并利润表", "合并现金流量表", NEW2),
                "CF": (10, 12, "合并现金流量表", _END_Q, NEW2)},
    "2026-H1": {"file": "古井贡B-2026-H1.pdf",
                "BS": (33, 36, "合并资产负债表", "母公司资产负债表", NEW2),
                "IS": (38, 40, "合并利润表", "母公司利润表", NEW2),
                "CF": (41, 43, "合并现金流量表", "母公司现金流量表", NEW2)},
    "2026-Q3": {"file": "古井贡B-2026-Q3.pdf",
                "BS": (6, 9, "合并资产负债表", "合并年初到报告期末利润表", NEW2),
                "IS": (9, 11, "合并年初到报告期末利润表", "合并年初到报告期末现金流量表", NEW2),
                "CF": (11, 12, "合并年初到报告期末现金流量表", _END_Q, NEW2)},
}
EXTRA.update(INTERIM)

TABLE_NAME = {"BS": "资产负债表", "IS": "利润表", "CF": "现金流量表"}

# ── 科目名词典：只用来把折成几行的科目名拼回去（不参与取数） ─────────────────
# 2001-2011 年报每行标签栏窄，长科目名会折成 2-3 行，数字可能落在任一行；
# 折行行距与正常行距相同，单凭坐标分不清，故用「拼接后仍是某个标准科目名的前缀」判定。
KNOWN_RAW = """
货币资金 结算备付金 拆出资金 交易性金融资产 以公允价值计量且其变动计入当期损益的金融资产 衍生金融资产
应收票据 应收账款 应收票据及应收账款 应收款项融资 预付款项 应收保费 应收分保账款 应收分保合同准备金
应收利息 应收股利 其他应收款 买入返售金融资产 存货 数据资源 合同资产 持有待售资产 划分为持有待售的资产
一年内到期的非流动资产 其他流动资产 流动资产合计 发放贷款和垫款 发放贷款及垫款 债权投资 可供出售金融资产
其他债权投资 持有至到期投资 长期应收款 长期股权投资 其他权益工具投资 其他非流动金融资产 投资性房地产
固定资产 在建工程 工程物资 固定资产清理 生产性生物资产 油气资产 使用权资产 无形资产 开发支出 商誉
长期待摊费用 递延所得税资产 其他非流动资产 非流动资产合计 资产总计 资产合计
短期借款 向中央银行借款 吸收存款及同业存放 拆入资金 交易性金融负债 以公允价值计量且其变动计入当期损益的金融负债
衍生金融负债 应付票据 应付账款 应付票据及应付账款 预收款项 合同负债 卖出回购金融资产款 代理买卖证券款
代理承销证券款 应付手续费及佣金 应付职工薪酬 应交税费 应付利息 应付股利 其他应付款 应付分保账款
保险合同准备金 持有待售负债 划分为持有待售的负债 一年内到期的非流动负债 其他流动负债 流动负债合计
长期借款 应付债券 优先股 永续债 租赁负债 长期应付款 长期应付职工薪酬 专项应付款 预计负债 递延收益
递延所得税负债 其他非流动负债 非流动负债合计 负债合计 实收资本或股本 股本 其他权益工具 资本公积 库存股
其他综合收益 专项储备 盈余公积 一般风险准备 未分配利润 外币报表折算差额 归属于母公司所有者权益合计
归属于母公司所有者权益或股东权益合计 归属于母公司股东权益合计 少数股东权益 所有者权益合计
所有者权益或股东权益合计 股东权益合计 负债和所有者权益总计 负债和所有者权益或股东权益总计 负债和股东权益总计
短期投资 应收补贴款 待摊费用 一年内到期的长期债权投资 长期投资 长期债权投资 合并价差 长期投资合计
固定资产原价 累计折旧 固定资产净值 固定资产减值准备 固定资产净额 固定资产合计 其他长期资产
无形资产及其他资产 无形资产及其他资产合计 递延税项 递延税项借项 递延税款借项 应付工资 应付福利费 应交税金
其他应交款 预提费用 一年内到期的长期负债 长期负债 长期负债合计 递延税款贷项 递延税项贷项 已归还投资
股本净额 法定公益金 外币报表折算价差 未确认的投资损失 负债及股东权益总计 负债与股东权益合计 负债及股东权益合计
营业总收入 营业收入 利息收入 已赚保费 手续费及佣金收入 营业总成本 营业成本 利息支出 手续费及佣金支出 退保金
赔付支出净额 提取保险责任准备金净额 保单红利支出 分保费用 营业税金及附加 税金及附加 销售费用 管理费用
研发费用 财务费用 利息费用 资产减值损失 信用减值损失 其他收益 投资收益 对联营企业和合营企业的投资收益
以摊余成本计量的金融资产终止确认收益 汇兑收益 净敞口套期收益 公允价值变动收益 公允价值变动净收益 资产处置收益
营业利润 营业外收入 营业外支出 非流动资产处置损失 非流动资产处置净损失 非流动资产毁损报废损失 利润总额
所得税费用 净利润 按经营持续性分类 持续经营净利润 终止经营净利润 按所有权归属分类
归属于母公司所有者的净利润 归属于母公司股东的净利润 少数股东损益 被合并单位合并前产生的利润
被合并方在合并前实现的净利润 其他综合收益的税后净额 归属母公司所有者的其他综合收益的税后净额
归属于少数股东的其他综合收益的税后净额 不能重分类进损益的其他综合收益 将重分类进损益的其他综合收益
重新计量设定受益计划变动额 权益法下不能转损益的其他综合收益 其他权益工具投资公允价值变动 企业自身信用风险公允价值变动
权益法下可转损益的其他综合收益 其他债权投资公允价值变动 金融资产重分类计入其他综合收益的金额
其他债权投资信用减值准备 可供出售金融资产公允价值变动损益 现金流量套期储备 外币财务报表折算差额
综合收益总额 归属于母公司所有者的综合收益总额 归属于少数股东的综合收益总额 每股收益 基本每股收益 稀释每股收益
主营业务收入 主营业务成本 主营业务税金及附加 主营业务利润 其他业务利润 其他业务亏损 营业费用 补贴收入 所得税
销售商品提供劳务收到的现金 客户存款和同业存放款项净增加额 向中央银行借款净增加额 向其他金融机构拆入资金净增加额
收到原保险合同保费取得的现金 收到再保险业务现金净额 保户储金及投资款净增加额 收取利息手续费及佣金的现金
拆入资金净增加额 回购业务资金净增加额 代理买卖证券收到的现金净额 收到的税费返还 收到其他与经营活动有关的现金
收到的其他与经营活动有关的现金 经营活动现金流入小计 现金流入小计 购买商品接受劳务支付的现金
客户贷款及垫款净增加额 存放中央银行和同业款项净增加额 支付原保险合同赔付款项的现金 拆出资金净增加额
支付利息手续费及佣金的现金 支付保单红利的现金 支付给职工以及为职工支付的现金 支付给职工及为职工支付的现金
支付的各项税费 支付其他与经营活动有关的现金 支付的其他与经营活动有关的现金 经营活动现金流出小计 现金流出小计
经营活动产生的现金流量净额 收回投资收到的现金 收回投资所收到的现金 取得投资收益收到的现金 取得投资收益所收到的现金
处置固定资产无形资产和其他长期资产收回的现金净额 处置固定资产无形资产和其他长期资产所收回的现金净额
处置固定资产无形资产和其他长期资产而收到的现金净额 处置子公司及其他营业单位收到的现金净额
收到其他与投资活动有关的现金 收到的其他与投资活动有关的现金 投资活动现金流入小计
购建固定资产无形资产和其他长期资产支付的现金 购建固定资产无形资产和其他长期资产所支付的现金 投资支付的现金
投资所支付的现金 质押贷款净增加额 取得子公司及其他营业单位支付的现金净额 支付其他与投资活动有关的现金
支付的其他与投资活动有关的现金 投资活动现金流出小计 投资活动产生的现金流量净额 吸收投资收到的现金
吸收投资所收到的现金 子公司吸收少数股东投资收到的现金 取得借款收到的现金 借款所收到的现金 发行债券收到的现金
收到其他与筹资活动有关的现金 收到的其他与筹资活动有关的现金 筹资活动现金流入小计 偿还债务支付的现金
偿还债务所支付的现金 分配股利利润或偿付利息支付的现金 分配股利利润或偿付利息所支付的现金
子公司支付给少数股东的股利利润 支付其他与筹资活动有关的现金 支付的其他与筹资活动有关的现金 筹资活动现金流出小计
筹资活动产生的现金流量净额 汇率变动对现金及现金等价物的影响 汇率变动对现金的影响 现金及现金等价物净增加额
现金及现金等价物净减少额 现金及现金等价物净增加减少额 期初现金及现金等价物余额 期末现金及现金等价物余额
处置固定资产无形资产和其他长期资产而收回的现金净额 处置子公司所收到的现金 债权性投资所支付的现金
权益性投资所支付的现金 收到少数股东投资 利息所支付的现金 分配股利或利润所支付的现金 分配股利所支付的现金
股本净额 其他业务利润亏损 提取保险合同准备金净额 处置交易性金融资产净增加额
"""


def nlab(s):
    """科目名归一：去空格/标点/编号/加减其中前缀/「(损失以…填列)」类括注，帐→账。"""
    s = (s or "").replace(" ", "").replace("　", "").replace("_", "").replace("＿", "")
    s = re.sub(r"[（(][^（()）]*填列[^（()）]*[)）]", "", s)
    s = re.sub(r"[（(](?:元/股|亏损|损失|净亏损|亏损总额|收益|已重述)[)）]", "", s)
    while True:
        t = re.sub(r"^(?:[（(][一二三四五六七八九十0-9]+[)）]|[一二三四五六七八九十]+[、.．]|\d+[、.．]"
                   r"|其中之[:：]?|其中[:：]?|加[:：]|减[:：]|加(?![权])|减(?![值]))", "", s)
        if t == s:
            break
        s = t
    s = re.sub(r"[、，,：:（）()“”\"'‘’\-－—.．/／]", "", s)
    return s.replace("帐", "账")


KNOWN = {nlab(x) for x in KNOWN_RAW.split()}


def is_prefix_of_known(s):
    return any(k.startswith(s) for k in KNOWN) if s else False

VALRE = re.compile(r"^[(（]?[-－]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d{2,4})[)）]?$")
SMALLINT = re.compile(r"^[(（]?[-－]?\d{1,3}[)）]?$")
DASH = re.compile(r"^[-—－–]+$")
NUMERAL = re.compile(r"^[（(]?[一二三四五六七八九十]+[)）]?[、.．]?$")
NOTE = re.compile(r"^(?:附注)?[（(]?[一二三四五六七八九十]*[)）]?[、.．]?[（(]?\d{1,3}(?:[,，、.．]\d{1,3})*[)）]?$")
HEADER = re.compile(r"编制单位|单位[:：（(]|^项目|\d{4}年\d{1,2}月\d{1,2}日|\d{4}年\d{1,2}月日|^\d{4}-\d{2}-\d{2}")
PREFIX_TOKENS = {"加": "加：", "减": "减：", "其中": "其中：", "加：": "加：", "减：": "减：", "其中：": "其中："}


def parse_num(t):
    neg = t.startswith(("(", "（")) or t.startswith(("-", "－"))
    s = re.sub(r"[(（)）,\-－]", "", t)
    v = float(s)
    return -v if neg else v


def words(pdf, a, b):
    fd, tmp = tempfile.mkstemp(suffix=".tsv")
    os.close(fd)
    try:
        subprocess.run([PDFTOTEXT, "-tsv", "-f", str(a), "-l", str(b), pdf, tmp], check=True)
        out = []
        with open(tmp, encoding="utf-8", errors="replace") as f:
            for ln in f:
                p = ln.rstrip("\n").split("\t")
                if len(p) < 12 or p[0] != "5":
                    continue
                out.append({"page": int(p[1]), "x0": float(p[6]), "y": float(p[7]),
                            "w": float(p[8]), "h": float(p[9]), "t": p[11]})
        return out
    finally:
        os.remove(tmp)


TRUNC = re.compile(r"^[(（]?-?\d{1,3}(?:,\d{3})*\.\d[)）]?$")


def join_wrapped_numbers(ws):
    """2010 年报个别格子太窄，金额最后一位折到下一行（如「2,097,226,867.7」+ 下方右对齐的「9」）。
    规则：小数只有 1 位的金额，若其正下方 30pt 内有一个右端对齐（±2pt）的单个数字 → 接回去。"""
    out = list(ws)
    drop = set()
    for i, w in enumerate(out):
        if not TRUNC.match(w["t"]):
            continue
        r = w["x0"] + w["w"]
        for j, d in enumerate(out):
            if j in drop or j == i or d["page"] != w["page"] or not re.fullmatch(r"\d", d["t"]):
                continue
            if 0 < d["y"] - w["y"] <= 30 and abs((d["x0"] + d["w"]) - r) <= 2:
                out[i] = dict(w, t=w["t"] + d["t"])
                drop.add(j)
                break
    return [w for k, w in enumerate(out) if k not in drop]


def lines_of(ws):
    ws = join_wrapped_numbers(ws)
    res = []
    for pg in sorted({w["page"] for w in ws}):
        pw = sorted([w for w in ws if w["page"] == pg], key=lambda w: (w["y"] + w["h"] / 2, w["x0"]))
        cur, cy = [], None
        for w in pw:
            c = w["y"] + w["h"] / 2
            if cy is None or abs(c - cy) <= 3.0:
                cur.append(w)
                cy = c if cy is None else (cy * (len(cur) - 1) + c) / len(cur)
            else:
                res.append({"page": pg, "y": cy, "ws": sorted(cur, key=lambda w: w["x0"])})
                cur, cy = [w], c
        if cur:
            res.append({"page": pg, "y": cy, "ws": sorted(cur, key=lambda w: w["x0"])})
    for ln in res:
        ln["text"] = "".join(w["t"] for w in ln["ws"])
    return res


def strip_numbering(s):
    s = re.sub(r"^\d+(?:\.\d+)*[、.．]?", "", s)
    s = re.sub(r"^[一二三四五六七八九十]+、", "", s)
    return s


def cut_block(lines, start_kw, end_kw):
    si = next((i for i, ln in enumerate(lines) if strip_numbering(ln["text"]).startswith(start_kw)), None)
    if si is None:
        raise ValueError(f"找不到起始标题「{start_kw}」")
    ei = next((i for i in range(si + 1, len(lines)) if end_kw in lines[i]["text"]), len(lines))
    return lines[si:ei]


def find_columns(block, n):
    edges = []
    for ln in block:
        for w in ln["ws"]:
            if VALRE.match(w["t"]):
                edges.append((w["x0"] + w["w"], w["x0"]))
    edges.sort()
    groups = []
    for e in edges:
        if groups and e[0] - groups[-1][-1][0] <= 6:
            groups[-1].append(e)
        else:
            groups.append([e])
    groups.sort(key=len, reverse=True)
    if len(groups) < n:
        raise ValueError(f"只聚出 {len(groups)} 列，登记为 {n} 列")
    top = sorted(groups[:n], key=lambda g: g[0][0])
    cols = []
    for g in top:
        rights = sorted(e[0] for e in g)
        cols.append({"right": rights[len(rights) // 2], "left": min(e[1] for e in g), "n": len(g)})
    return cols


def classify(ln, cols):
    """拆一行：标签词 + {列序号: 原印文本}。
    金额按右边缘归最近的列，容差 = 相邻列间距的 40%（个别行整行左移十几 pt，2005 年报实测 15.9pt）。"""
    vals, labs = {}, []
    gaps = [cols[k + 1]["right"] - cols[k]["right"] for k in range(len(cols) - 1)]
    tol_val = 0.4 * min(gaps) if gaps else 60.0
    for w in ln["ws"]:
        t, r = w["t"], w["x0"] + w["w"]
        c = (w["x0"] + r) / 2
        j = min(range(len(cols)), key=lambda k: abs(r - cols[k]["right"]))
        if VALRE.match(t) and abs(r - cols[j]["right"]) <= tol_val and r > cols[0]["left"] - 10:
            if j in vals:
                raise ValueError(f"p{ln['page']} 同一行同一列出现两个金额：{vals[j]} / {t}")
            vals[j] = t
            continue
        if SMALLINT.match(t) and abs(r - cols[j]["right"]) <= 4:
            vals[j] = t
            continue
        if DASH.match(t):
            k = next((k for k in range(len(cols)) if cols[k]["left"] - 8 <= c <= cols[k]["right"] + 6), None)
            if k is not None:
                vals[k] = t
                continue
        labs.append(t)
    # 去掉行首序号词、行尾附注号（像金额的词绝不当附注号删：宁可报错，不许静默丢数）
    if labs and NUMERAL.match(labs[0]):
        labs = labs[1:]
    while labs and not VALRE.match(labs[-1]) and (NOTE.match(labs[-1]) or labs[-1] in ("附注",)):
        labs = labs[:-1]
    stray = [t for t in labs if VALRE.match(t)]
    if stray:
        raise ValueError(f"p{ln['page']} 金额 {stray} 没归进任何列（科目「{''.join(labs)}」）")
    out = []
    for i, t in enumerate(labs):
        if i == 0 and t in PREFIX_TOKENS:
            out.append(PREFIX_TOKENS[t])
        else:
            out.append(t)
    return "".join(out), vals


def extract_table(pdf, spec):
    a, b, start_kw, end_kw, colmap = spec
    lines = lines_of(words(pdf, a, b))
    block = cut_block(lines, start_kw, end_kw)
    cols = find_columns(block, len(colmap))
    parsed = []
    for ln in block:
        if HEADER.search(ln["text"]):
            continue  # 表头行（编制单位/单位/日期/项目）不取数：2006 年报表头日期里的「31」曾被当成金额
        lab, vals = classify(ln, cols)
        parsed.append({"page": ln["page"], "y": ln["y"], "lab": lab, "vals": vals})
    rows = []
    for g in group_rows(parsed):
        vals = {}
        for p in g:
            vals.update(p["vals"])
        if not vals:
            continue  # 纯文字行（栏目标题等）
        lab = "".join(p["lab"] for p in g)
        rec = {"科目": lab, "页": g[0]["page"]}
        for j, code in enumerate(colmap):
            t = vals.get(j)
            rec[code] = None if (t is None or DASH.match(t)) else parse_num(t)
            rec[code + "_印"] = t
        rows.append(rec)
    return rows, cols


def group_rows(parsed):
    """把折行的标签碎片与数字行归成一行。

    规则：同页内，后一行并入当前行，当且仅当
      ① 后一行只有数字、没有标签，与上一行间距 ≤14.5pt，且它的数字列与本组已有数字的列不重叠；或
      ② 拼上后一行的标签后，仍是某个标准科目名的前缀（词典 KNOWN），且两行数字列不重叠；或
      ③ 词典认不出当前组（非标准科目名），且后一行是间距 ≤7pt 的纯文字（同一格内的折行）。
    """
    groups, i, n = [], 0, len(parsed)
    while i < n:
        g = [parsed[i]]
        filled = set(parsed[i]["vals"])
        j = i
        while j + 1 < n:
            nx, last = parsed[j + 1], parsed[j]
            if nx["page"] != last["page"]:
                break
            dy = nx["y"] - last["y"]
            if set(nx["vals"]) & filled:
                break
            if not nx["lab"]:
                if nx["vals"] and dy <= 14.5:
                    g.append(nx)
                    filled |= set(nx["vals"])
                    j += 1
                    continue
                break
            acc = nlab("".join(p["lab"] for p in g))
            cand = nlab("".join(p["lab"] for p in g) + nx["lab"])
            if dy <= 18 and is_prefix_of_known(cand):
                g.append(nx)
                filled |= set(nx["vals"])
                j += 1
                continue
            if dy <= 7 and not nx["vals"] and not is_prefix_of_known(acc):
                g.append(nx)
                j += 1
                continue
            break
        groups.append(g)
        i = j + 1
    return groups


def layout_pages(pdf, a, b):
    fd, tmp = tempfile.mkstemp(suffix=".txt")
    os.close(fd)
    try:
        subprocess.run([PDFTOTEXT, "-layout", "-f", str(a), "-l", str(b), pdf, tmp], check=True)
        with open(tmp, encoding="utf-8", errors="replace") as f:
            return f.read().split("\f")
    finally:
        os.remove(tmp)


KF_NUM = re.compile(r"[(（]?-?\d{1,3}(?:,\d{3})+(?:\.\d+)?[)）]?(?!\s*%)")


def extract_kf(pdf, year):
    """「主要会计数据」里的扣除非经常性损益后归母净利润。
    2008 起为三年表（本年/上年/前年，中间夹增减%）；2002-2007 只印本年；2001 年表以万元列示。
    返回 [{"年": y, "值": v, "页": p, "原文": 行}]"""
    pages = layout_pages(pdf, 1, 14)
    out = []
    for pi, pg in enumerate(pages, start=1):
        lines = pg.splitlines()
        for i, l in enumerate(lines):
            s = l.replace(" ", "")
            if "扣除非经" not in s or "每股" in s or "收益率" in s or "孰低" in s or "涉及" in s:
                continue
            if year == 2001:  # 「扣除非经常性损益后的净利润   2   798」单位万元
                m = re.search(r"扣除非经常性损益后的净利润\s+([\d\s]+)$", l.strip())
                if m:
                    v = int(m.group(1).replace(" ", "")) * 10000
                    out.append({"年": 2001, "值": float(v), "页": pi, "原文": l.strip(), "单位": "万元(表内原单位)"})
                    return out
                continue
            window = lines[max(0, i - 1):i + 3]
            wtxt = " ".join(window)
            if "每股" in wtxt or "收益率" in wtxt:
                continue
            nums = KF_NUM.findall(" ".join(lines[i:i + 3]) if year < 2008 else wtxt)
            if not nums:
                continue
            vals = [parse_num(t) for t in nums]
            if year >= 2008:
                if len(vals) < 3:
                    continue
                for k, y in enumerate((year, year - 1, year - 2)):
                    out.append({"年": y, "值": vals[k], "页": pi, "原文": re.sub(r"\s+", " ", wtxt.strip())[:120]})
            else:
                out.append({"年": year, "值": vals[0], "页": pi, "原文": re.sub(r"\s+", " ", l.strip())[:120]})
            return out
    return out


def extract_report(key, cfg):
    pdf = os.path.join(REPORT, cfg["file"])
    year = int(str(key)[:4])
    out = {"来源": "report/古井贡B/" + cfg["file"], "本年": year, "上年": year - 1,
           "说明": "合并报表本年列/上年列原印数字（含原印正负号）；None=该格空白或印「-」"}
    diag = {}
    for tk in ("BS", "IS", "CF"):
        spec = cfg[tk]
        rows, cols = extract_table(pdf, spec)
        colmap = spec[4]
        recs = []
        for r in rows:
            if r.get("C0") is None and r.get("C1") is None:
                continue  # 合并两列皆空（只母公司有数，或空格/「-」）→ 不写出
            recs.append({"科目": r["科目"], "本年": r.get("C0"), "上年": r.get("C1"), "页": r["页"]})
        out[TABLE_NAME[tk]] = recs
        out.setdefault("页码", {})[TABLE_NAME[tk]] = [spec[0], spec[1]]
        out.setdefault("列登记", {})[TABLE_NAME[tk]] = colmap
        diag[tk] = (rows, cols)
    # 中期报告的扣非在 _build_interim.py 里按季报版式单独取（表头列序与年报三年表不同）
    out["扣非归母净利润"] = [] if key in INTERIM else extract_kf(pdf, year)
    if key in INTERIM:
        out["说明"] = ("合并报表原印数字：资产负债表 本年=期末、上年=年初（上年末）；"
                     "利润表与现金流量表 本年=本期累计、上年=上年同期累计；None=空白或「-」")
    return out, diag


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dump = "--dump" in sys.argv
    keys = [int(a) if a.isdigit() else a for a in args] or (sorted(CONFIG) + list(EXTRA))
    os.makedirs(OUT, exist_ok=True)
    for key in keys:
        cfg = CONFIG.get(key) or EXTRA.get(key)
        if cfg is None:
            print("未登记:", key)
            continue
        out, diag = extract_report(key, cfg)
        name = f"gujing_extract_{key}.json"
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        summary = " ".join(f"{TABLE_NAME[t]}{len(diag[t][0])}行/{len(diag[t][1])}列"
                           for t in ("BS", "IS", "CF"))
        kf = " ".join(f"{e['年']}:{e['值']:,.2f}(p{e['页']})" for e in out["扣非归母净利润"])
        print(f"{key}: {summary} 扣非[{kf}] → _extract_json/{name}")
        if dump:
            for t in ("BS", "IS", "CF"):
                rows, cols = diag[t]
                print(f"  == {TABLE_NAME[t]} cols=" + str([(round(c['left']), round(c['right']), c['n']) for c in cols]))
                for r in rows:
                    print("   p%-3d %-34s | %s" % (r["页"], r["科目"][:34], " | ".join(
                        str(r.get(c + "_印") or "") for c in cfg[t][4])))


if __name__ == "__main__":
    main()
