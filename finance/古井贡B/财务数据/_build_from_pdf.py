# -*- coding: utf-8 -*-
"""古井贡B(000596) 年度三表 + 扣非 + 派生比率 → CSV；内置勾稽、双源交叉核验（校验不过不写出）。

数据血缘（2000-2025 · 26 年）：
  report/古井贡B/古井贡B-<年>.pdf（2001-2025 年报 25 份；2010 用 2011-06-02「补充后」版）
  → _extract_from_pdf.py（pdftotext 词坐标分列，原印数字，不经人工转录）→ _extract_json/
  → 本脚本：符号归一 → 逐份逐列勾稽 → 双源交叉核验 → 取数口径 → 写 CSV。

取数口径（重述口径）：
  Y 年 = 次年（Y+1）年报的上年比较列；2025 = 2025 年报本年列；2000 = 2001 年报上年列（唯一来源）。
  例外：2002/2005/2006 年报的现金流量表只印本年 → 2001/2004/2005 年现金流量取该年年报本年列。
  该年年报本年列用作交叉核验（cross_check），差异逐项列出（多为追溯重述）。

口径约定：
  - 单位 = 人民币元（年报原印），EPS 为元/股
  - 资产负债表按原印符号；「减：累计折旧 / 固定资产减值准备 / 库存股 / 已归还投资」一律记正数（减项）
  - 利润表费用、成本记正数；资产减值损失、信用减值损失统一按「损失为正」（2019 起报表改印
    「损失以“-”号填列」，本库已翻号，保证跨年同号）
  - 现金流量表各流入/流出行记正数，各「净额 / 净增加额」带实际符号
  - 2000-2005 为老准则（《企业会计制度》）报表：见 README「口径断点」，
    与新准则同义的科目并入同一行，老准则独有科目放表尾「【老准则】」行
  - 空 = 该年报表无此科目或无数

用法：
  python3 _build_from_pdf.py            # 校验 + 交叉核验 + 写 CSV
  python3 _build_from_pdf.py --check    # 只校验不写
  python3 _build_from_pdf.py --mutate   # 覆盖率变异对照：逐格 +1 元，看是否有勾稽式报错
"""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from _extract_from_pdf import nlab  # noqa: E402
import derived  # noqa: E402

SRC = os.path.join(HERE, "_extract_json")
YEARS = list(range(2000, 2026))
REPORTS = list(range(2001, 2026))
OLD = set(range(2001, 2007))          # 老准则格式的年报（2001-2006 年报，两列都是老格式）
CF_NO_PRIOR = {2002, 2005, 2006}      # 这三份年报的现金流量表只印本年
INT_REPORTS = {2001, 2002, 2003, 2004}  # 印到元（无分位）的年报
TOL = 0.005
TOL_INT = 2.0                         # 印到元的年报：个别小计有 1-2 元四舍五入尾差，单列放行
TABLES = ("资产负债表", "利润表", "现金流量表")

# 已知的报表自身问题 → 覆盖为空（逐条说明，README 同步）
OVERRIDES = {
    # 2007 年报现金流量表「上年同期」栏：期初现金空白、期末现金印成本年净增加额（24,155,154.94），
    # 与 2006 年末货币资金 126,323,268.78 不符；老准则 2006 年报不列期初期末 → 无第二来源，留空。
    ("现金流量表", "期末现金及现金等价物余额", 2006): None,
}
# 两行对调：2007 年报资产负债表把「在建工程 / 工程物资」两行印反（期末、期初两列都反）。
# 证据：同一份 2007 年报的管理层讨论与在建工程附注均为在建工程 37,234,859.66（期初 38,250,105.55）；
#       2006 年报资产负债表本年列为在建工程 38,250,105.55、工程物资 1,178,458.93；2008 年报比较列与附注亦同。
# 2006 年末数取自 2007 年报期初列 → 对调回来。（2007 年末取 2008 年报比较列，本就正确。）
SWAPS = {("资产负债表", 2006): [("在建工程", "工程物资")]}
SPLIT_FALLBACK = {"应收票据及应收账款": ("应收票据", "应收账款"), "应付票据及应付账款": ("应付票据", "应付账款")}
FALLBACK_LOG = []


# ── 读取 + 符号归一 ─────────────────────────────────────────────────────────
def load(key):
    with open(os.path.join(SRC, f"gujing_extract_{key}.json"), encoding="utf-8") as f:
        return json.load(f)


RAW = {r: load(r) for r in REPORTS}
RAW["2010-原版"] = load("2010-原版")

# 2001 年报利润表按「对利润的贡献」印号（减项印括号负数、财务费用净收益印正数、
# 「加：少数股东损益」印正数=少数股东承担亏损）→ 换成费用为正的通行口径
NEG_IS_2001 = {nlab(x) for x in ("主营业务成本", "主营业务税金及附加", "营业费用", "管理费用",
                                  "财务费用", "营业外支出", "所得税", "少数股东损益")}


def is_cf_net(n):
    return n.endswith("现金流量净额") or "现金等价物净增加额" in n or "现金等价物净减少额" in n


def norm_val(r, table, n, v):
    if v is None:
        return None
    if r == 2001 and table == "利润表" and n in NEG_IS_2001:
        return -v
    if r == 2001 and table == "现金流量表" and not is_cf_net(n):
        return abs(v)  # 2001 年报流出印括号负数
    return v


# 「其中」子项：报表只在第一个子项前印「其中：」，后续子项不印 → 按父项登记的子项名续判
SUB_CHILDREN = {
    "应收票据及应收账款": {"应收票据", "应收账款"}, "其他应收款": {"应收利息", "应收股利"},
    "应付票据及应付账款": {"应付票据", "应付账款"}, "其他应付款": {"应付利息", "应付股利"},
    "存货": {"数据资源"}, "无形资产": {"数据资源"}, "开发支出": {"数据资源"},
    "应付债券": {"优先股", "永续债"}, "其他权益工具": {"优先股", "永续债"},
    "财务费用": {"利息费用", "利息收入"}, "吸收投资收到的现金": {"子公司吸收少数股东投资收到的现金"},
    "分配股利利润或偿付利息支付的现金": {"子公司支付给少数股东的股利利润"},
    "盈余公积": {"法定公益金"},
}


def rows_of(key, table):
    """「其中」子项判定：印了「其中」的行；或紧跟父项、名字是该父项登记子项的行。
    后一条不依赖「其中」二字——空白的「其中：应付利息」行在抽取时被丢弃后，紧随的「应付股利」仍是子项
    （2026 中报实证：漏判则 17.97 亿应付股利被重复加总）。老版报表子项排在父项之前，不会误判。"""
    r = int(str(key)[:4])
    out = []
    parent = None  # 当前父项（非子项的上一行）
    for e in RAW[key][table]:
        n = nlab(e["科目"])
        if e["科目"].startswith("其中"):
            sub = True
        elif n in SUB_CHILDREN.get(parent, ()):
            sub = True
        else:
            sub, parent = False, n
        out.append({"raw": e["科目"], "n": n, "page": e["页"], "sub": sub,
                    "本年": norm_val(r, table, n, e["本年"]), "上年": norm_val(r, table, n, e["上年"])})
    return out


# ── 标准科目（CSV 行序）+ 别名 ──────────────────────────────────────────────
IS_ROWS = ["营业总收入", "营业收入", "营业总成本", "营业成本", "税金及附加", "销售费用", "管理费用", "研发费用",
           "财务费用", "其中：利息费用", "其中：利息收入", "资产减值损失", "信用减值损失", "其他收益", "投资收益",
           "其中：对联营企业和合营企业的投资收益", "公允价值变动收益", "资产处置收益", "营业利润", "营业外收入",
           "营业外支出", "利润总额", "所得税费用", "净利润", "归母净利润", "少数股东损益",
           "被合并方在合并前实现的净利润", "其他综合收益的税后净额", "综合收益总额", "基本每股收益", "稀释每股收益",
           "扣非归母净利润",
           "【老准则】主营业务利润", "【老准则】其他业务利润", "【老准则】营业利润", "【老准则】补贴收入"]
IS_NEW = {
    "营业总收入": ["营业总收入"], "营业收入": ["营业收入"], "营业总成本": ["营业总成本"], "营业成本": ["营业成本"],
    "税金及附加": ["税金及附加", "营业税金及附加"], "销售费用": ["销售费用"], "管理费用": ["管理费用"],
    "研发费用": ["研发费用"], "财务费用": ["财务费用"], "其中：利息费用": ["利息费用"], "其中：利息收入": ["利息收入"],
    "资产减值损失": ["资产减值损失"], "信用减值损失": ["信用减值损失"], "其他收益": ["其他收益"],
    "投资收益": ["投资收益"], "其中：对联营企业和合营企业的投资收益": ["对联营企业和合营企业的投资收益"],
    "公允价值变动收益": ["公允价值变动收益", "公允价值变动净收益"], "资产处置收益": ["资产处置收益"],
    "营业利润": ["营业利润"], "营业外收入": ["营业外收入"], "营业外支出": ["营业外支出"], "利润总额": ["利润总额"],
    "所得税费用": ["所得税费用"], "净利润": ["净利润"],
    "归母净利润": ["归属于母公司所有者的净利润", "归属于母公司股东的净利润"], "少数股东损益": ["少数股东损益"],
    "被合并方在合并前实现的净利润": ["被合并单位合并前产生的利润", "被合并方在合并前实现的净利润"],
    "其他综合收益的税后净额": ["其他综合收益的税后净额", "其他综合收益"], "综合收益总额": ["综合收益总额"],
    "基本每股收益": ["基本每股收益"], "稀释每股收益": ["稀释每股收益"],
}
IS_OLD = {
    "营业收入": ["主营业务收入"], "营业成本": ["主营业务成本"], "税金及附加": ["主营业务税金及附加"],
    "销售费用": ["营业费用"], "管理费用": ["管理费用"], "财务费用": ["财务费用"], "投资收益": ["投资收益"],
    "营业外收入": ["营业外收入"], "营业外支出": ["营业外支出"],
    "利润总额": ["利润总额", "亏损总额"], "所得税费用": ["所得税"],      # 2004 年报亏损年印「四、亏损总额」「五、净亏损」
    "归母净利润": ["净利润", "净亏损"], "少数股东损益": ["少数股东损益"],
    "【老准则】主营业务利润": ["主营业务利润"], "【老准则】其他业务利润": ["其他业务利润", "其他业务亏损"],
    "【老准则】营业利润": ["营业利润"], "【老准则】补贴收入": ["补贴收入"],
}

BS_ROWS = ["货币资金", "交易性金融资产", "应收票据", "应收账款", "应收票据及应收账款", "应收款项融资", "预付款项",
           "应收利息", "应收股利", "其他应收款", "买入返售金融资产", "存货", "合同资产", "一年内到期的非流动资产", "其他流动资产",
           "流动资产合计", "可供出售金融资产", "持有至到期投资", "债权投资", "其他债权投资", "长期应收款",
           "长期股权投资", "其他权益工具投资", "其他非流动金融资产", "投资性房地产", "固定资产", "在建工程",
           "工程物资", "固定资产清理", "生产性生物资产", "使用权资产", "无形资产", "开发支出", "商誉",
           "长期待摊费用", "递延所得税资产", "其他非流动资产", "非流动资产合计", "资产总计",
           "短期借款", "交易性金融负债", "应付票据", "应付账款", "应付票据及应付账款", "预收款项", "合同负债",
           "应付职工薪酬", "应交税费", "应付利息", "应付股利", "其他应付款", "一年内到期的非流动负债",
           "其他流动负债", "流动负债合计", "长期借款", "应付债券", "租赁负债", "长期应付款", "专项应付款",
           "预计负债", "递延收益", "递延所得税负债", "其他非流动负债", "非流动负债合计", "负债合计",
           "股本", "资本公积", "减：库存股", "其他综合收益", "专项储备", "盈余公积", "一般风险准备", "未分配利润",
           "外币报表折算差额", "归母权益合计", "少数股东权益", "所有者权益合计", "负债和所有者权益总计",
           "【老准则】短期投资", "【老准则】应收补贴款", "【老准则】待摊费用", "【老准则】一年内到期的长期债权投资",
           "【老准则】长期债权投资", "【老准则】合并价差", "【老准则】长期投资合计", "【老准则】固定资产原价",
           "【老准则】减：累计折旧", "【老准则】固定资产净值", "【老准则】减：固定资产减值准备",
           "【老准则】固定资产合计", "【老准则】其他长期资产", "【老准则】无形资产及其他资产合计",
           "【老准则】递延税款借项", "【老准则】应付工资", "【老准则】应付福利费", "【老准则】应交税金",
           "【老准则】其他应交款", "【老准则】预提费用", "【老准则】长期负债合计", "【老准则】递延税款贷项",
           "【老准则】减：已归还投资", "【老准则】其中：法定公益金", "【老准则】资产负债表日后提议分配的现金股利",
           "【老准则】未确认的投资损失"]
BS_COMMON = {
    "货币资金": ["货币资金"], "应收票据": ["应收票据"], "应收账款": ["应收账款"],
    "预付款项": ["预付款项", "预付账款"], "应收利息": ["应收利息"], "应收股利": ["应收股利"],
    "其他应收款": ["其他应收款"], "存货": ["存货"], "其他流动资产": ["其他流动资产"], "流动资产合计": ["流动资产合计"],
    "长期股权投资": ["长期股权投资"], "在建工程": ["在建工程"], "工程物资": ["工程物资"],
    "固定资产清理": ["固定资产清理"], "无形资产": ["无形资产"], "长期待摊费用": ["长期待摊费用"],
    "资产总计": ["资产总计", "资产合计"], "短期借款": ["短期借款"], "应付票据": ["应付票据"], "应付账款": ["应付账款"],
    "预收款项": ["预收款项", "预收账款"], "应付股利": ["应付股利"], "其他应付款": ["其他应付款"],
    "一年内到期的非流动负债": ["一年内到期的非流动负债", "一年内到期的长期负债", "一年内到期长期借款"],
    "其他流动负债": ["其他流动负债"],
    "流动负债合计": ["流动负债合计"], "长期借款": ["长期借款"], "应付债券": ["应付债券"], "长期应付款": ["长期应付款"],
    "专项应付款": ["专项应付款"], "预计负债": ["预计负债"], "负债合计": ["负债合计"],
    "股本": ["实收资本或股本", "股本"], "资本公积": ["资本公积"], "盈余公积": ["盈余公积"], "未分配利润": ["未分配利润"],
    "外币报表折算差额": ["外币报表折算差额", "外币报表折算价差"], "少数股东权益": ["少数股东权益"],
    "负债和所有者权益总计": ["负债和所有者权益总计", "负债和所有者权益或股东权益总计", "负债及股东权益总计",
                   "负债与股东权益合计", "负债及股东权益合计", "负债和股东权益总计"],
}
BS_NEW = dict(BS_COMMON, **{
    "交易性金融资产": ["交易性金融资产", "以公允价值计量且其变动计入当期损益的金融资产"],
    "买入返售金融资产": ["买入返售金融资产"],
    "应收票据及应收账款": ["应收票据及应收账款"], "应收款项融资": ["应收款项融资"], "合同资产": ["合同资产"],
    "一年内到期的非流动资产": ["一年内到期的非流动资产"], "可供出售金融资产": ["可供出售金融资产"],
    "持有至到期投资": ["持有至到期投资"], "债权投资": ["债权投资"], "其他债权投资": ["其他债权投资"],
    "长期应收款": ["长期应收款"], "其他权益工具投资": ["其他权益工具投资"], "其他非流动金融资产": ["其他非流动金融资产"],
    "投资性房地产": ["投资性房地产"], "固定资产": ["固定资产"], "生产性生物资产": ["生产性生物资产"],
    "使用权资产": ["使用权资产"], "开发支出": ["开发支出"], "商誉": ["商誉"], "递延所得税资产": ["递延所得税资产"],
    "其他非流动资产": ["其他非流动资产"], "非流动资产合计": ["非流动资产合计"],
    "交易性金融负债": ["交易性金融负债", "以公允价值计量且其变动计入当期损益的金融负债"],
    "应付票据及应付账款": ["应付票据及应付账款"], "合同负债": ["合同负债"], "应付职工薪酬": ["应付职工薪酬"],
    "应交税费": ["应交税费"], "应付利息": ["应付利息"], "租赁负债": ["租赁负债"], "递延收益": ["递延收益"],
    "递延所得税负债": ["递延所得税负债"], "其他非流动负债": ["其他非流动负债"], "非流动负债合计": ["非流动负债合计"],
    "减：库存股": ["库存股"], "其他综合收益": ["其他综合收益"], "专项储备": ["专项储备"], "一般风险准备": ["一般风险准备"],
    "归母权益合计": ["归属于母公司所有者权益合计", "归属于母公司所有者权益或股东权益合计", "归属于母公司股东权益合计"],
    "所有者权益合计": ["所有者权益合计", "所有者权益或股东权益合计", "股东权益合计"],
})
BS_OLD = dict(BS_COMMON, **{
    "固定资产": ["固定资产净额"], "归母权益合计": ["股东权益合计"],
    "【老准则】短期投资": ["短期投资"], "【老准则】应收补贴款": ["应收补贴款"], "【老准则】待摊费用": ["待摊费用"],
    "【老准则】一年内到期的长期债权投资": ["一年内到期的长期债权投资"], "【老准则】长期债权投资": ["长期债权投资"],
    "【老准则】合并价差": ["合并价差"], "【老准则】长期投资合计": ["长期投资合计"],
    "【老准则】固定资产原价": ["固定资产原价"], "【老准则】减：累计折旧": ["累计折旧"],
    "【老准则】固定资产净值": ["固定资产净值"], "【老准则】减：固定资产减值准备": ["固定资产减值准备"],
    "【老准则】固定资产合计": ["固定资产合计"], "【老准则】其他长期资产": ["其他长期资产"],
    "【老准则】无形资产及其他资产合计": ["无形资产及其他资产合计"],
    "【老准则】递延税款借项": ["递延税款借项", "递延税项借项"], "【老准则】应付工资": ["应付工资"],
    "【老准则】应付福利费": ["应付福利费"], "【老准则】应交税金": ["应交税金"], "【老准则】其他应交款": ["其他应交款"],
    "【老准则】预提费用": ["预提费用"], "【老准则】长期负债合计": ["长期负债合计"],
    "【老准则】递延税款贷项": ["递延税款贷项", "递延税项贷项"], "【老准则】减：已归还投资": ["已归还投资"],
    "【老准则】股本净额": ["股本净额"],
    "【老准则】资产负债表日后提议分配的现金股利": ["资产负债表日后提议分配的现金股利"],
    "【老准则】其中：法定公益金": ["法定公益金", "公益金"], "【老准则】未确认的投资损失": ["未确认的投资损失"],
})
BS_MINUS = {"减：库存股", "【老准则】减：累计折旧", "【老准则】减：固定资产减值准备", "【老准则】减：已归还投资"}

CF_ROWS = ["销售商品、提供劳务收到的现金", "收到的税费返还", "收到其他与经营活动有关的现金", "经营活动现金流入小计",
           "购买商品、接受劳务支付的现金", "支付给职工以及为职工支付的现金", "支付的各项税费",
           "支付其他与经营活动有关的现金", "经营活动现金流出小计", "经营活动产生的现金流量净额",
           "收回投资收到的现金", "取得投资收益收到的现金", "处置固定资产、无形资产和其他长期资产收回的现金净额",
           "处置子公司及其他营业单位收到的现金净额", "收到其他与投资活动有关的现金", "投资活动现金流入小计",
           "购建固定资产、无形资产和其他长期资产支付的现金", "投资支付的现金", "取得子公司及其他营业单位支付的现金净额",
           "支付其他与投资活动有关的现金", "投资活动现金流出小计", "投资活动产生的现金流量净额",
           "吸收投资收到的现金", "其中：子公司吸收少数股东投资收到的现金", "取得借款收到的现金", "发行债券收到的现金",
           "收到其他与筹资活动有关的现金", "筹资活动现金流入小计", "偿还债务支付的现金",
           "分配股利、利润或偿付利息支付的现金", "其中：子公司支付给少数股东的股利、利润",
           "支付其他与筹资活动有关的现金", "筹资活动现金流出小计", "筹资活动产生的现金流量净额",
           "汇率变动对现金及现金等价物的影响", "现金及现金等价物净增加额", "期初现金及现金等价物余额",
           "期末现金及现金等价物余额"]
CF_ALIAS = {
    "销售商品、提供劳务收到的现金": ["销售商品提供劳务收到的现金"], "收到的税费返还": ["收到的税费返还"],
    "收到其他与经营活动有关的现金": ["收到其他与经营活动有关的现金", "收到的其他与经营活动有关的现金"],
    "经营活动现金流入小计": ["经营活动现金流入小计"],
    "购买商品、接受劳务支付的现金": ["购买商品接受劳务支付的现金"],
    "支付给职工以及为职工支付的现金": ["支付给职工以及为职工支付的现金", "支付给职工及为职工支付的现金"],
    "支付的各项税费": ["支付的各项税费", "支付的各项税款"],
    "支付其他与经营活动有关的现金": ["支付其他与经营活动有关的现金", "支付的其他与经营活动有关的现金"],
    "经营活动现金流出小计": ["经营活动现金流出小计"], "经营活动产生的现金流量净额": ["经营活动产生的现金流量净额"],
    "收回投资收到的现金": ["收回投资收到的现金", "收回投资所收到的现金"],
    "取得投资收益收到的现金": ["取得投资收益收到的现金", "取得投资收益所收到的现金"],
    "处置固定资产、无形资产和其他长期资产收回的现金净额": [
        "处置固定资产无形资产和其他长期资产收回的现金净额", "处置固定资产无形资产和其他长期资产所收回的现金净额",
        "处置固定资产无形资产和其他长期资产而收到的现金净额", "处置固定资产无形资产和其他长期资产而收回的现金净额",
        "和其他长期资产收回的现金"],  # 2010 年报该行科目名首段折行未拼上（2009 年数 286,598.23 与 2009 年报本年列一致）
    "处置子公司及其他营业单位收到的现金净额": ["处置子公司及其他营业单位收到的现金净额", "处置子公司所收到的现金"],
    "收到其他与投资活动有关的现金": ["收到其他与投资活动有关的现金", "收到的其他与投资活动有关的现金"],
    "投资活动现金流入小计": ["投资活动现金流入小计"],
    "购建固定资产、无形资产和其他长期资产支付的现金": [
        "购建固定资产无形资产和其他长期资产支付的现金", "购建固定资产无形资产和其他长期资产所支付的现金"],
    "投资支付的现金": ["投资支付的现金", "投资所支付的现金", "权益性投资所支付的现金", "债权性投资所支付的现金"],
    "取得子公司及其他营业单位支付的现金净额": ["取得子公司及其他营业单位支付的现金净额"],
    "支付其他与投资活动有关的现金": ["支付其他与投资活动有关的现金", "支付的其他与投资活动有关的现金"],
    "投资活动现金流出小计": ["投资活动现金流出小计"], "投资活动产生的现金流量净额": ["投资活动产生的现金流量净额"],
    "吸收投资收到的现金": ["吸收投资收到的现金", "吸收投资所收到的现金", "收到少数股东投资"],
    "其中：子公司吸收少数股东投资收到的现金": ["子公司吸收少数股东投资收到的现金"],
    "取得借款收到的现金": ["取得借款收到的现金", "借款所收到的现金", "取得借款所收到的现金"],
    "发行债券收到的现金": ["发行债券收到的现金"],
    "收到其他与筹资活动有关的现金": ["收到其他与筹资活动有关的现金", "收到的其他与筹资活动有关的现金"],
    "筹资活动现金流入小计": ["筹资活动现金流入小计"],
    "偿还债务支付的现金": ["偿还债务支付的现金", "偿还债务所支付的现金"],
    "分配股利、利润或偿付利息支付的现金": ["分配股利利润或偿付利息支付的现金", "分配股利利润或偿付利息所支付的现金",
                             "分配股利或利润所支付的现金", "分配股利所支付的现金", "利息所支付的现金",
                             "分配股利利润和偿付利息所支付的现金"],
    "其中：子公司支付给少数股东的股利、利润": ["子公司支付给少数股东的股利利润"],
    "支付其他与筹资活动有关的现金": ["支付其他与筹资活动有关的现金", "支付的其他与筹资活动有关的现金"],
    "筹资活动现金流出小计": ["筹资活动现金流出小计"], "筹资活动产生的现金流量净额": ["筹资活动产生的现金流量净额"],
    "汇率变动对现金及现金等价物的影响": ["汇率变动对现金及现金等价物的影响", "汇率变动对现金的影响"],
    "现金及现金等价物净增加额": ["现金及现金等价物净增加额", "现金及现金等价物净减少额", "现金及现金等价物净增加减少额"],
    "期初现金及现金等价物余额": ["期初现金及现金等价物余额"], "期末现金及现金等价物余额": ["期末现金及现金等价物余额"],
}
SECTIONS = ["经营", "投资", "筹资", "汇总"]


def inv(alias_map):
    out = {}
    for std, al in alias_map.items():
        for a in al:
            out[nlab(a)] = std
    return out


INV = {("利润表", "new"): inv(IS_NEW), ("利润表", "old"): inv(IS_OLD),
       ("资产负债表", "new"): inv(BS_NEW), ("资产负债表", "old"): inv(BS_OLD),
       ("现金流量表", "new"): inv(CF_ALIAS), ("现金流量表", "old"): inv(CF_ALIAS)}


def era(key):
    return "old" if int(str(key)[:4]) in OLD else "new"


def mapped(key, table):
    """→ 行列表，每行加 std（标准科目名或 None）。现金流量表按段落把通用「现金流入/流出小计」落到对应活动。"""
    rs = rows_of(key, table)
    m = INV[(table, era(key))]
    sec = 0
    for r in rs:
        n = r["n"]
        std = m.get(n)
        if std is None and n not in IGNORED and len(n) >= 6:
            # 科目名尾巴丢了（跨页 / 折行未拼上）：唯一前缀兜底，并标记供人工复核
            cands = {s for a, s in m.items() if a.startswith(n)}
            if len(cands) == 1:
                std = cands.pop()
                r["by_prefix"] = True
        if table == "现金流量表":
            if n in ("现金流入小计", "现金流出小计"):
                std = f"{SECTIONS[sec]}活动{n}"
            if std and std.endswith("现金流量净额"):
                sec = min(sec + 1, 3)
        r["std"] = std
    if table == "利润表":
        fix_impairment_sign(rs)
    return rs


def fix_impairment_sign(rs):
    """2019 起报表把资产/信用减值损失移到营业利润加项段、印「损失以“-”号填列」→ 翻号成「损失为正」。
    判据：该行位于「其他收益/投资收益/公允价值变动收益」之后即为加项段。"""
    pos_add = [i for i, r in enumerate(rs) if r.get("std") in ("其他收益", "投资收益", "公允价值变动收益")]
    first_add = min(pos_add) if pos_add else None
    for i, r in enumerate(rs):
        if r.get("std") in ("资产减值损失", "信用减值损失"):
            r["in_add_block"] = first_add is not None and i > first_add
            if r["in_add_block"]:
                for per in ("本年", "上年"):
                    if r[per] is not None:
                        r[per] = -r[per]


# ── 勾稽 ───────────────────────────────────────────────────────────────────
def close(a, b, tol):
    """一边为空（该格空白）时按 0 比：推算为 0 而报表空白视为相符。"""
    if a is None and b is None:
        return True
    return abs((a or 0.0) - (b or 0.0)) <= tol


def tol_of(key):
    return TOL_INT if int(str(key)[:4]) in INT_REPORTS else TOL


def val(rs, std, per):
    for r in rs:
        if r.get("std") == std and r[per] is not None:
            return r[per]
    return None


def contrib(r, per):
    v = r[per]
    if v is None:
        return 0.0
    return -abs(v) if r.get("std") in BS_MINUS else v


BS_TOTALS_NEW = ["流动资产合计", "非流动资产合计", "资产总计", "流动负债合计", "非流动负债合计", "负债合计",
                 "归母权益合计", "所有者权益合计", "负债和所有者权益总计"]
BS_TOTALS_OLD = ["流动资产合计", "【老准则】长期投资合计", "【老准则】固定资产合计", "【老准则】无形资产及其他资产合计",
                 "资产总计", "流动负债合计", "【老准则】长期负债合计", "负债合计", "归母权益合计", "负债和所有者权益总计"]
# 老准则中间小计：「固定资产净值/净额」（固定资产小段）、「股本净额」（股本−已归还投资）
BS_INTERMEDIATE_OLD = {"【老准则】固定资产净值", "固定资产", "【老准则】股本净额"}

# 识别了、但有意不写进三表 CSV 的行（其他综合收益明细、综合收益归属、持续/终止经营拆分）
IGNORED = {nlab(x) for x in (
    "持续经营净利润", "终止经营净利润", "按经营持续性分类", "按所有权归属分类",
    "归属母公司所有者的其他综合收益的税后净额", "归属于少数股东的其他综合收益的税后净额",
    "不能重分类进损益的其他综合收益", "将重分类进损益的其他综合收益", "重新计量设定受益计划变动额",
    "权益法下不能转损益的其他综合收益", "其他权益工具投资公允价值变动", "企业自身信用风险公允价值变动",
    "权益法下可转损益的其他综合收益", "其他债权投资公允价值变动", "金融资产重分类计入其他综合收益的金额",
    "其他债权投资信用减值准备", "可供出售金融资产公允价值变动损益", "现金流量套期储备", "外币财务报表折算差额",
    "归属于母公司所有者的综合收益总额", "归属于少数股东的综合收益总额", "每股收益", "数据资源",
    "以后将重分类进损益的其他综合收益", "以后不能重分类进损益的其他综合收益", "以后将重分类进损益的其",
    "非流动资产处置损失", "非流动资产处置利得", "非流动资产处置净损失")}


def bs_checks(key, rs, per):
    res = []
    e = era(key)
    totals = BS_TOTALS_NEW if e == "new" else BS_TOTALS_OLD
    inter = BS_INTERMEDIATE_OLD if e == "old" else set()
    idx = {}
    for i, r in enumerate(rs):
        if r.get("std") in totals and r[per] is not None:
            idx.setdefault(r["std"], i)

    def seg(a, b, skip=()):
        s = 0.0
        for r in rs[a + 1:b]:
            if r["sub"] or r.get("std") in totals or r.get("std") in inter or r.get("std") in skip:
                continue
            s += contrib(r, per)
        return s

    def add(name, lhs, rhs):
        res.append((name, lhs, rhs))

    ta, tl = idx.get("资产总计"), idx.get("负债合计")
    if ta is None or tl is None:
        res.append(("找不到资产总计/负债合计", None, 0))
        return res
    # 资产各小段（老准则「长期投资合计」有的年份不印 → 固定资产小段从「固定资产原价」起算）
    prev = -1
    for s in [t for t in totals if t in idx and idx[t] <= ta]:
        if s == "资产总计":
            add("资产总计=全部资产项", seg(-1, ta), rs[ta][per])
            continue
        start = prev
        if s == "【老准则】固定资产合计":
            g0 = next((i for i, r in enumerate(rs) if r.get("std") == "【老准则】固定资产原价"), None)
            if g0 is not None:
                start = g0 - 1
        add(f"{s}=段内各项", seg(start, idx[s]), rs[idx[s]][per])
        prev = idx[s]
    # 负债各小段
    prev = ta
    for s in [t for t in totals if t in idx and ta < idx[t] <= tl]:
        if s == "负债合计":
            add("负债合计=全部负债项", seg(ta, tl), rs[tl][per])
        else:
            add(f"{s}=段内各项", seg(prev, idx[s]), rs[idx[s]][per])
            prev = idx[s]
    # 权益
    mi = next((i for i, r in enumerate(rs) if r.get("std") == "少数股东权益"), None)
    ep = idx.get("归母权益合计")
    if ep is not None:
        start = mi if (e == "old" and mi is not None and mi < ep) else tl
        add("归母权益=权益各项", seg(start, ep, skip=("少数股东权益",)), rs[ep][per])
    minority = val(rs, "少数股东权益", per) or 0.0
    grand = val(rs, "负债和所有者权益总计", per)
    if e == "new":
        eq = val(rs, "所有者权益合计", per)
        if ep is not None:
            add("所有者权益=归母+少数", (rs[ep][per] or 0) + minority, eq)
        add("总计=负债+所有者权益", (rs[tl][per] or 0) + (eq or 0), grand)
    else:
        add("总计=负债+少数+股东权益", (rs[tl][per] or 0) + minority + (val(rs, "归母权益合计", per) or 0), grand)
        net_cap = val(rs, "【老准则】股本净额", per)
        if net_cap is not None:
            add("股本净额=股本-已归还投资", (val(rs, "股本", per) or 0) - abs(val(rs, "【老准则】减：已归还投资", per) or 0),
                net_cap)
        gross, dep = val(rs, "【老准则】固定资产原价", per), val(rs, "【老准则】减：累计折旧", per)
        net = val(rs, "【老准则】固定资产净值", per)
        if gross is not None and net is not None:
            add("固定资产净值=原价-累计折旧", gross - abs(dep or 0), net)
            imp, net2 = val(rs, "【老准则】减：固定资产减值准备", per), val(rs, "固定资产", per)
            if net2 is not None:  # 有的年份不印「固定资产净额」（无减值准备时）
                add("固定资产净额=净值-减值准备", net - abs(imp or 0), net2)
    add("资产总计=负债和权益总计", rs[ta][per], grand)
    return res


def is_checks(key, rs, per):
    res = []
    g = lambda s: val(rs, s, per)  # noqa: E731
    z = lambda s: g(s) or 0.0      # noqa: E731
    if era(key) == "old":
        rev = z("营业收入")
        res.append(("主营业务利润=收入-成本-税金", rev - z("营业成本") - z("税金及附加"), g("【老准则】主营业务利润")))
        res.append(("营业利润=主营利润+其他业务-三费", z("【老准则】主营业务利润") + z("【老准则】其他业务利润")
                    - z("销售费用") - z("管理费用") - z("财务费用"), g("【老准则】营业利润")))
        res.append(("利润总额=营业利润+投资+补贴+营业外", z("【老准则】营业利润") + z("投资收益") + z("【老准则】补贴收入")
                    + z("营业外收入") - z("营业外支出"), g("利润总额")))
        uninv = next((r[per] for r in rs if r["n"] in ("未确认的投资损失", "未确认投资损失") and r[per] is not None), 0.0)
        res.append(("净利润=利润总额-所得税-少数股东损益", z("利润总额") - z("所得税费用") - z("少数股东损益") + uninv,
                    g("归母净利润")))
        return res
    cost_items = ["营业成本", "税金及附加", "销售费用", "管理费用", "研发费用", "财务费用"]
    imp_in_cost = [r for r in rs if r.get("std") == "资产减值损失" and not r.get("in_add_block")]
    if g("营业总成本") is not None:
        s = sum(z(x) for x in cost_items) + sum((r[per] or 0) for r in imp_in_cost)
        res.append(("营业总成本=各成本费用项", s, g("营业总成本")))
    adds = z("其他收益") + z("投资收益") + z("公允价值变动收益") + z("资产处置收益")
    for r in rs:
        if r.get("std") in ("资产减值损失", "信用减值损失") and r.get("in_add_block") and r[per] is not None:
            adds -= r[per]   # 已翻成「损失为正」
    top = z("营业总收入") if g("营业总收入") is not None else z("营业收入")
    res.append(("营业利润=营业总收入-营业总成本+各加项", top - z("营业总成本") + adds, g("营业利润")))
    res.append(("利润总额=营业利润+营业外收入-营业外支出", z("营业利润") + z("营业外收入") - z("营业外支出"), g("利润总额")))
    res.append(("净利润=利润总额-所得税", z("利润总额") - z("所得税费用"), g("净利润")))
    res.append(("净利润=归母+少数(+被合并方合并前)", z("归母净利润") + z("少数股东损益") + z("被合并方在合并前实现的净利润"),
                g("净利润")))
    if g("综合收益总额") is not None:
        res.append(("综合收益总额=净利润+其他综合收益", z("净利润") + z("其他综合收益的税后净额"), g("综合收益总额")))
    if g("营业总收入") is not None and g("营业收入") is not None:
        # 古井无金融类收入（利息收入/已赚保费/手续费收入行均为空）→ 营业总收入 = 营业收入
        res.append(("营业总收入=营业收入", z("营业收入"), g("营业总收入")))
    return res


def cf_checks(key, rs, per):
    res = []
    nets = {}
    # 按位置切段：本段 = 上一段净额之后到本段净额
    bounds = [i for i, r in enumerate(rs) if r.get("std", "") and r["std"].endswith("现金流量净额")]
    start = -1
    for k, sec in enumerate(SECTIONS[:3]):
        net_i = next((i for i in bounds if rs[i]["std"] == f"{sec}活动产生的现金流量净额"), None)
        if net_i is None:
            res.append((f"{sec}活动净额行缺失", None, 0))
            continue
        seg = rs[start + 1:net_i]
        in_i = next((j for j, r in enumerate(seg) if r.get("std") == f"{sec}活动现金流入小计"), None)
        out_i = next((j for j, r in enumerate(seg) if r.get("std") == f"{sec}活动现金流出小计"), None)
        body = lambda rows: sum((r[per] or 0) for r in rows if not r["sub"])  # noqa: E731
        if in_i is not None:
            ins = body(seg[:in_i])
            res.append((f"{sec}流入小计=各流入项", ins, seg[in_i][per]))
            in_total = seg[in_i][per] or 0
            out_from = in_i + 1
        else:
            in_total, out_from = 0.0, 0
        if out_i is not None:
            outs = body(seg[out_from:out_i])
            res.append((f"{sec}流出小计=各流出项", outs, seg[out_i][per]))
            out_total = seg[out_i][per] or 0
        else:
            out_total = body(seg[out_from:])
        res.append((f"{sec}净额=流入-流出", in_total - out_total, rs[net_i][per]))
        nets[sec] = rs[net_i][per] or 0
        start = net_i
    fx = val(rs, "汇率变动对现金及现金等价物的影响", per) or 0.0
    chg = val(rs, "现金及现金等价物净增加额", per)
    res.append(("净增加额=三项净额+汇率", sum(nets.values()) + fx, chg))
    beg, end = val(rs, "期初现金及现金等价物余额", per), val(rs, "期末现金及现金等价物余额", per)
    if beg is not None and end is not None:
        res.append(("期末=期初+净增加额", beg + (chg or 0), end))
    return res


CHECKS = {"资产负债表": bs_checks, "利润表": is_checks, "现金流量表": cf_checks}


def periods(key, table):
    r = int(str(key)[:4])
    if table == "现金流量表" and r in CF_NO_PRIOR:
        return ["本年"]
    return ["本年", "上年"]


def run_checks(key, table, rs=None):
    rs = rs if rs is not None else mapped(key, table)
    out = []
    for per in periods(key, table):
        if per == "上年" and all(r["上年"] is None for r in rs):
            continue
        for name, lhs, rhs in CHECKS[table](key, rs, per):
            ok = close(lhs, rhs, tol_of(key))
            exact = close(lhs, rhs, TOL)
            out.append((per, name, lhs, rhs, ok, exact))
    return out


def validate_all(verbose=True):
    fails, tails, n = [], [], 0
    for key in REPORTS + ["2010-原版"]:
        for t in TABLES:
            for per, name, lhs, rhs, ok, exact in run_checks(key, t):
                n += 1
                if not ok:
                    fails.append((key, t, per, name, lhs, rhs))
                elif not exact:
                    tails.append((key, t, per, name, lhs, rhs))
    if verbose:
        print(f"勾稽：{n} 条，失败 {len(fails)}，元级尾差放行 {len(tails)}")
        for f in fails:
            print("  ❌ %s %s %s %s: 推算 %s vs 报表 %s" % f)
        for f in tails:
            print("  ⚠️ 尾差 %s %s %s %s: 推算 %s vs 报表 %s" % f)
    return fails, tails


def unmapped_report():
    out = []
    for key in REPORTS + ["2010-原版"]:
        for t in TABLES:
            for r in mapped(key, t):
                if r.get("std") is None and r["n"] not in IGNORED:
                    out.append((key, t, r["raw"], r["本年"], r["上年"]))
    return out


# ── 双源交叉核验：Y 年报本年列 vs Y+1 年报上年列 ─────────────────────────────
# 老式现金流量表把一个新准则科目拆成几行（权益性/债权性投资支出、分红与付息分列）→ 同一标准科目求和
# 2019 年报（新金融工具准则首年）比较列同时印新旧两行：交易性金融资产 0.00 + 以公允价值计量…金融资产 622,892.96 → 求和
SUM_STD = {"投资支付的现金", "分配股利、利润或偿付利息支付的现金", "吸收投资收到的现金", "交易性金融资产"}
SKIP_SUB = {"应收利息", "应收股利", "应付利息", "应付股利"}
COLLISIONS = []   # 两行映射到同一标准科目、数又不同 → 必须人工过目（不许静默丢）


def collect(rs, per, key=None, table=None):
    d = {}
    for r in rs:
        s = r.get("std")
        if not s or r[per] is None:
            continue
        v = abs(r[per]) if s in BS_MINUS else r[per]
        if s in d:
            if s in SUM_STD and not r["sub"]:
                d[s] += v
            elif abs(d[s] - v) > TOL and (key, table, per, s) not in KNOWN_DUP:
                COLLISIONS.append((key, table, per, s, d[s], v, r["raw"]))
            continue
        if r["sub"] and s in SKIP_SUB:
            continue  # 2018 起应收/应付利息、股利是「其他应收/应付款」的其中项，不冒充 2017 前的独立科目
        d[s] = v
    return d


KNOWN_DUP = set()


def std_values(key, table, per):
    return collect(mapped(key, table), per, key, table)


def cross_check():
    diffs = []
    for y in range(2001, 2025):
        for t in TABLES:
            if t == "现金流量表" and (y + 1) in CF_NO_PRIOR:
                continue
            if era(y) != era(y + 1):
                continue  # 2006 年：老准则原表 vs 2007 年报新准则比较列，不逐项比（见 README）
            a, b = std_values(y, t, "本年"), std_values(y + 1, t, "上年")
            for s in sorted(set(a) | set(b)):
                va, vb = a.get(s), b.get(s)
                if va is None or vb is None:
                    if (va or 0) == 0 and (vb or 0) == 0:
                        continue
                    diffs.append((y, t, s, va, vb, "仅一边有"))
                elif abs(va - vb) > max(TOL_INT if y in INT_REPORTS or (y + 1) in INT_REPORTS else TOL, 0):
                    diffs.append((y, t, s, va, vb, "不等"))
    return diffs


# ── 扣非 ───────────────────────────────────────────────────────────────────
# 扣非与归母口径对不上的年份 → 留空（原始披露值见 README「扣非」节）：
#   2002/2003/2004 年的利润表取次年年报重述数（2003 年报把 1,300 万所得税追溯回 2001；
#   2004/2005 年报补计合并纳税少缴所得税、华安证券减值），而扣非只有当年年报的重述前数，没有重述后金额。
KF_BASIS_MISMATCH = {2002, 2003, 2004}


def kf_series():
    """Y 年取「最早一份列出 Y 的后续年报」（重述口径），都没有才取 Y 年报本年；其余来源交叉核验。"""
    src = {}
    for key in REPORTS:
        for e in RAW[key].get("扣非归母净利润", []):
            src.setdefault(e["年"], []).append((key, e["值"], e["页"]))
    out, notes = {}, []
    for y in YEARS:
        cands = sorted(src.get(y, []), key=lambda x: x[0])
        later = [c for c in cands if c[0] > y]
        pick = later[0] if later else (cands[0] if cands else None)
        out[y] = None if (pick is None or y in KF_BASIS_MISMATCH) else pick[1]
        vals = {round(c[1], 2) for c in cands}
        if len(vals) > 1:
            notes.append((y, [(c[0], c[1], c[2]) for c in cands], pick[0]))
    return out, notes


# ── 取数 → 年度表 ───────────────────────────────────────────────────────────
def source_of(table, y):
    if y == 2025:
        return 2025, "本年"
    if table == "现金流量表" and (y + 1) in CF_NO_PRIOR:
        return y, "本年"
    return y + 1, "上年"


def build_table(table, std_rows):
    cache = {}
    series = {s: [] for s in std_rows}
    for y in YEARS:
        key, per = source_of(table, y)
        if key not in cache:
            cache[key] = mapped(key, table)
        rs = cache[key]
        got = collect(rs, per, key, table)
        if era(key) == "old" and table == "利润表" and "营业收入" in got:
            got["营业总收入"] = got["营业收入"]   # 老准则主营业务收入同时落「营业总收入」行（README 注明）
        if era(key) == "old" and table == "资产负债表" and "固定资产" not in got \
                and "【老准则】固定资产净值" in got and "【老准则】减：固定资产减值准备" not in got:
            got["固定资产"] = got["【老准则】固定资产净值"]  # 未印「净额」且无减值准备时，净额=净值（README 注明）
        for a, b in SWAPS.get((table, y), []):
            got[a], got[b] = got.get(b), got.get(a)
        # 2018 版报表只印「应收/应付票据及账款」合并行 → 拆项用该年年报本年列回填（两项之和须与合并行分毫相等）
        if table == "资产负债表" and key != y:
            for combo, parts in SPLIT_FALLBACK.items():
                if combo in got and any(p not in got for p in parts):
                    own = collect(mapped(y, table), "本年", y, table)
                    if all(p in own for p in parts) and abs(sum(own[p] for p in parts) - got[combo]) <= TOL:
                        for p in parts:
                            got[p] = own[p]
                        FALLBACK_LOG.append(f"{y} {combo} {got[combo]:,.2f} = " +
                                            " + ".join(f"{p} {own[p]:,.2f}" for p in parts) + f"（取 {y} 年报本年列）")
        for s in std_rows:
            v = got.get(s)
            if (table, s, y) in OVERRIDES:
                v = OVERRIDES[(table, s, y)]
            series[s].append(v)
    return series


def drop_empty(series, std_rows):
    return [(s, series[s]) for s in std_rows if any(v is not None for v in series[s])]


def fmt(v):
    if v is None:
        return ""
    s = f"{v:.2f}"
    if abs(v - round(v, 2)) > 1e-9:
        s = f"{v:.4f}".rstrip("0")
    return s


def write_csv(name, rows, note):
    path = os.path.join(HERE, name)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow([note])
        w.writerow(["科目"] + [str(y) for y in YEARS])
        for s, vs in rows:
            w.writerow([s] + [fmt(v) for v in vs])
    print(f"  写出 {name}：{len(rows)} 行 × {len(YEARS)} 年")


# ── 派生比率（通用底 derived.py + 白酒定制层） ───────────────────────────────
def build_ratios(PL, BS, CF):
    common, unmatched = derived.compute_common_ratios(PL, BS, CF)
    N = len(YEARS)

    def row(d, k):
        return d.get(k) or [None] * N

    def ratio(a, b):
        return [None if (x is None or y in (None, 0)) else x / y for x, y in zip(a, b)]

    def growth(a):
        return [None] + [None if (a[i] is None or a[i - 1] in (None, 0)) else a[i] / a[i - 1] - 1
                         for i in range(1, N)]

    def plus(*rows_):
        out = []
        for vals in zip(*rows_):
            out.append(None if all(v is None for v in vals) else sum(v or 0 for v in vals))
        return out

    rev, parent, kf = row(PL, "营业收入"), row(PL, "归母净利润"), row(PL, "扣非归母净利润")
    custom = [
        ("营业收入增速", growth(rev)),
        ("归母净利润增速", growth(parent)),
        ("扣非归母净利润增速", growth(kf)),
        ("税金及附加/营业收入（消费税负担）", ratio(row(PL, "税金及附加"), rev)),
        ("现金含量 经营现金流/归母净利润", ratio(row(CF, "经营活动产生的现金流量净额"), parent)),
        ("销售收现比 销售商品提供劳务收到的现金/营业收入", ratio(row(CF, "销售商品、提供劳务收到的现金"), rev)),
        ("蓄水池 (预收款项+合同负债)/营业收入", ratio(plus(row(BS, "预收款项"), row(BS, "合同负债")), rev)),
        ("(应收票据+应收款项融资)/营业收入", ratio(plus(row(BS, "应收票据"), row(BS, "应收款项融资")), rev)),
        ("扣非/归母", ratio(kf, parent)),
        ("商誉/归母权益", ratio(row(BS, "商誉"), row(BS, "归母权益合计"))),
        ("Capex/归母净利润", ratio([None if v is None else abs(v) for v in row(CF, "购建固定资产、无形资产和其他长期资产支付的现金")],
                                parent)),
    ]
    rows = [(n, v) for n, v, _f in common] + custom
    return rows, unmatched


def main():
    check_only = "--check" in sys.argv
    if "--mutate" in sys.argv:
        return mutate()
    fails, tails = validate_all()
    um = unmapped_report()
    print(f"未映射到标准科目的行：{len(um)}")
    for key, t, raw, a, b in um:
        print(f"  · {key} {t} 「{raw}」 本年={a} 上年={b}")
    diffs = cross_check()
    print(f"双源交叉核验（Y 年报本年列 vs Y+1 年报上年列）：差异 {len(diffs)} 格")
    for y, t, s, va, vb, kind in diffs:
        print(f"  Δ {y} {t} {s}: 该年年报 {va} vs 次年年报 {vb}（{kind}）")
    for key in REPORTS:  # 撞车检查覆盖每份年报两列
        for t in TABLES:
            for per in periods(key, t):
                collect(mapped(key, t), per, key, t)
    seen = sorted(set(COLLISIONS), key=str)
    print(f"同一标准科目被两行映射且数不同：{len(seen)} 处")
    for c in seen:
        print("  ⚠️ %s %s %s %s: 先取 %s，又见 %s「%s」" % c)
    COLLISIONS.clear()
    kf, kf_notes = kf_series()
    print("扣非多来源不一致：")
    for y, cands, picked in kf_notes:
        print(f"  {y}: " + "；".join(f"{k}年报 p{p} {v:,.2f}" for k, v, p in cands) + f" → 取 {picked} 年报")
    if fails:
        print("❌ 勾稽未通过，不写出 CSV")
        sys.exit(1)
    if check_only:
        return
    PLs = build_table("利润表", IS_ROWS)
    PLs["扣非归母净利润"] = [kf[y] for y in YEARS]
    BSs = build_table("资产负债表", BS_ROWS)
    CFs = build_table("现金流量表", CF_ROWS)
    PL, BS, CF = drop_empty(PLs, IS_ROWS), drop_empty(BSs, BS_ROWS), drop_empty(CFs, CF_ROWS)
    print("合并行拆项回填：")
    for ln in FALLBACK_LOG:
        print("  ·", ln)
    note = ("# 单位: 人民币元(EPS 元/股), 26 年 2000-2025, 来源: report/古井贡B/ 一手年报 PDF;"
            " Y 年取 Y+1 年报上年列(重述口径), 2000-2005 为老准则(见 README)")
    write_csv("利润表.csv", PL, note)
    write_csv("资产负债表.csv", BS, note)
    write_csv("现金流量表.csv", CF, note)
    ratios, unmatched = build_ratios(dict(PL), dict(BS), dict(CF))
    write_csv("财务比率.csv", ratios,
              "# 派生比率: 从本目录三表计算, 比率为小数(如 0.7981 = 79.81%), 26 年 2000-2025; 前半通用底(scripts/derived.py), 后半白酒定制")
    if unmatched:
        print("  derived 未匹配：", "、".join(sorted(set(unmatched))))


def mutate():
    """逐格 +1 元：若无任何勾稽式由通过变失败 → 该格未被恒等式覆盖（列出）。"""
    uncovered = {}
    total = 0
    for key in REPORTS:
        for t in TABLES:
            base = mapped(key, t)
            base_res = run_checks(key, t, base)
            base_ok = {(p, n) for p, n, _l, _r, ok, _e in base_res if ok}
            for i, r in enumerate(base):
                for per in periods(key, t):
                    if r[per] is None:
                        continue
                    total += 1
                    mut = [dict(x) for x in base]
                    mut[i][per] = r[per] + 1.0 if key not in INT_REPORTS else r[per] + 5.0
                    res = run_checks(key, t, mut)
                    broke = any(ok is False and (p, n) in base_ok for p, n, _l, _r, ok, _e in res)
                    if not broke:
                        uncovered.setdefault((t, r.get("std") or "「" + r["raw"] + "」"), []).append(f"{key}{per[0]}")
    print(f"变异对照：{total} 格，未被任何勾稽式覆盖 {sum(len(v) for v in uncovered.values())} 格")
    for (t, s), where in sorted(uncovered.items()):
        print(f"  {t} {s}: {len(where)} 格（{'、'.join(where[:8])}{'…' if len(where) > 8 else ''}）")


if __name__ == "__main__":
    main()
