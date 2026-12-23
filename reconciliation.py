"""
Unified reconciliation engine.
Combines Chinese accounting data + Russian contribution data
into a single bilingual view.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
from parsers.chinese_reports import (
    parse_osv_xls,
    parse_balance_xls,
    get_account,
    AccountLine,
)


# Fixed rate used in Russian reconciliation (can be made configurable)
DEFAULT_RATE = 6.7


@dataclass
class Money:
    cny: float = 0.0
    usd: float = 0.0
    note: str = ""

    def to_usd(self, rate: float = DEFAULT_RATE) -> float:
        if self.usd:
            return self.usd
        return self.cny / rate if rate else 0.0

    def to_cny(self, rate: float = DEFAULT_RATE) -> float:
        if self.cny:
            return self.cny
        return self.usd * rate if rate else 0.0


@dataclass
class ReconBlock:
    """One section of the reconciliation report"""
    id: str
    title_ru: str
    title_cn: str
    lines: list[dict] = field(default_factory=list)
    total_cny: float = 0.0
    total_usd: float = 0.0
    note_ru: str = ""
    note_cn: str = ""
    source_docs: list[str] = field(default_factory=list)


@dataclass
class UnifiedReconciliation:
    period: str
    rate: float
    company_amma: str = "阿妈花卉 (Amma)"
    company_yicheng: str = "绥芬河易橙 (Yicheng)"

    # Core numbers
    inflows: ReconBlock = None
    expenses_yicheng: ReconBlock = None
    expenses_amma: ReconBlock = None
    non_cash_assets: ReconBlock = None
    cash_on_hand: ReconBlock = None
    summary: ReconBlock = None

    raw_amma_osv: dict = None
    raw_amma_balance: dict = None
    messages: list[str] = field(default_factory=list)


def build_reconciliation(
    amma_osv_path: str,
    amma_balance_path: str,
    rate: float = DEFAULT_RATE,
    # Russian-side contribution totals (from their file)
    cash_contributions_usd: float = 473870.0,
    bank_transfers_usd: float = 2269219.35,
    bank_transfers_cny: float = 1769464.02,
    # Known from Russian reconciliation file
    yicheng_expenses_cny: dict = None,
    post_period_inflows_usd: float = 116740.52,
) -> UnifiedReconciliation:
    """
    Build unified reconciliation from Chinese reports + known Russian figures.
    """

    osv = parse_osv_xls(amma_osv_path)
    balance = parse_balance_xls(amma_balance_path)

    recon = UnifiedReconciliation(
        period=osv.get("period") or balance.get("date") or "2026-10",
        rate=rate,
        raw_amma_osv=osv,
        raw_amma_balance=balance,
    )

    # ─── 1. INFLOWS (what was sent to China) ───
    cny_as_usd = bank_transfers_cny / rate
    total_inflows_usd = cash_contributions_usd + bank_transfers_usd + cny_as_usd

    recon.inflows = ReconBlock(
        id="inflows",
        title_ru="Поступления в Китай (взносы + переводы)",
        title_cn="汇入中国（出资 + 转账）",
        lines=[
            {
                "label_ru": "Наличные взносы (от учредителей)",
                "label_cn": "现金出资（股东）",
                "cny": cash_contributions_usd * rate,
                "usd": cash_contributions_usd,
                "source": "Взносы / 出资明细",
            },
            {
                "label_ru": "Безналичные переводы (USD)",
                "label_cn": "银行转账（美元）",
                "cny": bank_transfers_usd * rate,
                "usd": bank_transfers_usd,
                "source": "Взносы / 出资明细",
            },
            {
                "label_ru": "Безналичные переводы (CNY → USD)",
                "label_cn": "银行转账（人民币折美元）",
                "cny": bank_transfers_cny,
                "usd": cny_as_usd,
                "source": "Взносы / 出资明细",
            },
        ],
        total_cny=total_inflows_usd * rate,
        total_usd=total_inflows_usd,
        note_ru=f"Курс пересчёта: 1 USD = {rate} CNY",
        note_cn=f"换算汇率：1美元 = {rate} 人民币",
        source_docs=["Взносы 现金和非现金支付的投资"],
    )

    # ─── 2. AMMA expenses from OSV ───
    def exp(code: str) -> float:
        acc = get_account(osv, code)
        return acc.ytd_debit if acc else 0.0

    amma_cogs = exp("5401")
    amma_selling = exp("5601")
    amma_admin = exp("5602")
    amma_finance = exp("5603")
    amma_total_exp = amma_cogs + amma_selling + amma_admin + amma_finance

    recon.expenses_amma = ReconBlock(
        id="expenses_amma",
        title_ru="Расходы Амма (накопленно)",
        title_cn="阿妈支出（累计）",
        lines=[
            {"label_ru": "Себестоимость (5401)", "label_cn": "主营业务成本", "cny": amma_cogs, "usd": amma_cogs / rate, "source": "ОСВ Амма"},
            {"label_ru": "Коммерческие (5601)", "label_cn": "销售费用", "cny": amma_selling, "usd": amma_selling / rate, "source": "ОСВ Амма"},
            {"label_ru": "Управленческие (5602)", "label_cn": "管理费用", "cny": amma_admin, "usd": amma_admin / rate, "source": "ОСВ Амма"},
            {"label_ru": "Финансовые (5603)", "label_cn": "财务费用", "cny": amma_finance, "usd": amma_finance / rate, "source": "ОСВ Амма"},
        ],
        total_cny=amma_total_exp,
        total_usd=amma_total_exp / rate,
        source_docs=["科目余额表 Амма"],
    )

    # ─── 3. Yicheng expenses (from Russian file, until we have their OSV) ───
    if yicheng_expenses_cny is None:
        yicheng_expenses_cny = {
            "5401": 9783101.22,
            "5403": 1202.17,
            "5601": 3860.30,
            "5602": 1025793.28,
            "5603": -2458.81,
        }

    yicheng_total = sum(yicheng_expenses_cny.values())
    recon.expenses_yicheng = ReconBlock(
        id="expenses_yicheng",
        title_ru="Расходы Ичэн (накопленно)",
        title_cn="易橙支出（累计）",
        lines=[
            {"label_ru": "Себестоимость (5401)", "label_cn": "主营业务成本", "cny": yicheng_expenses_cny["5401"], "usd": yicheng_expenses_cny["5401"] / rate, "source": "ОСВ Ичэн"},
            {"label_ru": "Налоги (5403)", "label_cn": "税金及附加", "cny": yicheng_expenses_cny["5403"], "usd": yicheng_expenses_cny["5403"] / rate, "source": "ОСВ Ичэн"},
            {"label_ru": "Коммерческие (5601)", "label_cn": "销售费用", "cny": yicheng_expenses_cny["5601"], "usd": yicheng_expenses_cny["5601"] / rate, "source": "ОСВ Ичэн"},
            {"label_ru": "Управленческие (5602)", "label_cn": "管理费用", "cny": yicheng_expenses_cny["5602"], "usd": yicheng_expenses_cny["5602"] / rate, "source": "ОСВ Ичэн"},
            {"label_ru": "Финансовые (5603)", "label_cn": "财务费用", "cny": yicheng_expenses_cny["5603"], "usd": yicheng_expenses_cny["5603"] / rate, "source": "ОСВ Ичэн"},
        ],
        total_cny=yicheng_total,
        total_usd=yicheng_total / rate,
        source_docs=["科目余额表 Ичэн"],
    )

    # ─── 4. Non-cash assets ───
    cash_acc = get_account(osv, "1002")
    cash_cny = cash_acc.closing_debit if cash_acc else 0.0
    # Also cash on hand
    cash_hand = get_account(osv, "1001")
    cash_hand_cny = cash_hand.closing_debit if cash_hand else 0.0

    recv = get_account(osv, "1122")
    recv_cny = recv.closing_debit if recv else 0.0

    prep = get_account(osv, "1123")
    prep_cny = prep.closing_debit if prep else 0.0

    other_recv = get_account(osv, "1221")
    other_recv_cny = other_recv.closing_debit if other_recv else 0.0

    fa = get_account(osv, "1601")
    fa_cny = fa.closing_debit if fa else 0.0

    # Advances received (client money!)
    advances = get_account(osv, "2203")
    advances_cny = advances.closing_credit if advances else 0.0

    # From Russian file we also know Yicheng receivables etc.
    # For prototype we use Amma numbers + known combined figures
    yicheng_recv = 1318780.09
    yicheng_notes = 85440.0
    yicheng_prep = 12000.0
    yicheng_other = 184093.53
    yicheng_cash = 160257.91

    total_recv = recv_cny + yicheng_recv + yicheng_notes
    total_prep = prep_cny + yicheng_prep
    total_other = other_recv_cny + yicheng_other
    total_fa = fa_cny
    total_non_cash = total_recv + total_prep + total_other + total_fa

    recon.non_cash_assets = ReconBlock(
        id="non_cash",
        title_ru="Неденежные активы на конец периода",
        title_cn="非现金资产（期末）",
        lines=[
            {
                "label_ru": "Дебиторская задолженность (Амма + Ичэн + векселя)",
                "label_cn": "应收账款（含票据）",
                "cny": total_recv,
                "usd": total_recv / rate,
                "source": "ОСВ Амма + ОСВ Ичэн",
                "detail_ru": f"Амма {recv_cny:,.2f} + Ичэн {yicheng_recv:,.2f} + векселя {yicheng_notes:,.2f}",
            },
            {
                "label_ru": "Авансы выданные поставщикам",
                "label_cn": "预付账款",
                "cny": total_prep,
                "usd": total_prep / rate,
                "source": "ОСВ",
            },
            {
                "label_ru": "Прочая дебиторка",
                "label_cn": "其他应收款",
                "cny": total_other,
                "usd": total_other / rate,
                "source": "ОСВ",
            },
            {
                "label_ru": "Основные средства (оборудование Амма)",
                "label_cn": "固定资产（阿妈设备）",
                "cny": total_fa,
                "usd": total_fa / rate,
                "source": "ОСВ Амма / Баланс",
            },
        ],
        total_cny=total_non_cash,
        total_usd=total_non_cash / rate,
        note_ru="Эти активы ещё не вернулись в виде денег на счета",
        note_cn="这些资产尚未以现金形式回到账户",
        source_docs=["科目余额表 Амма", "科目余额表 Ичэн", "资产负债表"],
    )

    # ─── 5. Cash on hand ───
    total_cash_cny = cash_cny + cash_hand_cny + yicheng_cash
    recon.cash_on_hand = ReconBlock(
        id="cash",
        title_ru="Деньги на счетах (по учёту)",
        title_cn="账面银行存款",
        lines=[
            {"label_ru": "Амма — расчётные счета", "label_cn": "阿妈银行存款", "cny": cash_cny, "usd": cash_cny / rate, "source": "ОСВ Амма 1002"},
            {"label_ru": "Амма — касса", "label_cn": "阿妈库存现金", "cny": cash_hand_cny, "usd": cash_hand_cny / rate, "source": "ОСВ Амма 1001"},
            {"label_ru": "Ичэн — банк", "label_cn": "易橙银行存款", "cny": yicheng_cash, "usd": yicheng_cash / rate, "source": "ОСВ Ичэн"},
        ],
        total_cny=total_cash_cny,
        total_usd=total_cash_cny / rate,
        source_docs=["科目余额表 Амма", "科目余额表 Ичэн"],
    )

    # ─── 6. SUMMARY ───
    total_expenses = amma_total_exp + yicheng_total
    # Remaining from sent money (simplified Russian logic)
    remaining_from_sent = total_inflows_usd - (total_expenses / rate) - (total_non_cash / rate)

    recon.summary = ReconBlock(
        id="summary",
        title_ru="Итоговая сверка",
        title_cn="综合对账结果",
        lines=[
            {
                "label_ru": "① Отправлено в Китай (всего)",
                "label_cn": "① 汇入中国合计",
                "cny": total_inflows_usd * rate,
                "usd": total_inflows_usd,
                "highlight": True,
            },
            {
                "label_ru": "② Все расходы (Амма + Ичэн)",
                "label_cn": "② 全部支出（阿妈+易橙）",
                "cny": total_expenses,
                "usd": total_expenses / rate,
            },
            {
                "label_ru": "③ Неденежные активы",
                "label_cn": "③ 非现金资产",
                "cny": total_non_cash,
                "usd": total_non_cash / rate,
            },
            {
                "label_ru": "④ Деньги на счетах (факт по книгам)",
                "label_cn": "④ 账面银行存款",
                "cny": total_cash_cny,
                "usd": total_cash_cny / rate,
                "highlight": True,
            },
            {
                "label_ru": "Авансы клиентов Амма (ещё не отгружено)",
                "label_cn": "阿妈预收账款（未发货）",
                "cny": advances_cny,
                "usd": advances_cny / rate,
                "warning": True,
                "detail_ru": "Это деньги покупателей, а не учредителей. В учёте проходят как 预收账款.",
                "detail_cn": "这是客户的钱，不是股东出资。在账上记为预收账款。",
            },
        ],
        total_cny=0,
        total_usd=0,
        note_ru=(
            "Важно: большая часть поступлений на счета Амма в октябре — это авансы покупателей (预收账款), "
            "а не взносы учредителей. Поэтому сверка «взносы − расходы» требует осторожной интерпретации."
        ),
        note_cn=(
            "重要：阿妈10月银行入账大部分是客户预收款（预收账款），不是股东出资。"
            "因此「出资−支出」的对账需要谨慎理解。"
        ),
        source_docs=["Сверка", "ОСВ Амма", "ОСВ Ичэн", "Взносы"],
    )

    # Messages / insights
    recon.messages = [
        f"Курс в сверке: 1 USD = {rate} CNY. Реальный банковский курс в октябре ≈ 6.92.",
        f"Авансы клиентов Амма на 31.10: ¥{advances_cny:,.2f} — товар ещё не отгружен.",
        f"Деньги на счетах (Амма+Ичэн): ¥{total_cash_cny:,.2f} ≈ ${total_cash_cny/rate:,.2f}",
        "Часть переводов Sunflower проходит в учёте как авансы покупателей, а не как вклад.",
    ]

    return recon
