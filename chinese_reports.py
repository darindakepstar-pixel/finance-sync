"""
Parsers for Chinese small-enterprise accounting reports
(会小企 forms: 科目余额表, 资产负债表, 利润表)
"""

from __future__ import annotations
import re
from dataclasses import dataclass, field
from typing import Optional
import xlrd
import openpyxl


@dataclass
class AccountLine:
    code: str
    name: str
    name_ru: str = ""
    opening_debit: float = 0.0
    opening_credit: float = 0.0
    period_debit: float = 0.0
    period_credit: float = 0.0
    ytd_debit: float = 0.0
    ytd_credit: float = 0.0
    closing_debit: float = 0.0
    closing_credit: float = 0.0
    level: int = 0  # 0 = main account, 1+ = sub

    @property
    def closing_balance(self) -> float:
        """Positive = debit balance, negative = credit balance"""
        return self.closing_debit - self.closing_credit

    @property
    def is_subaccount(self) -> bool:
        return self.level > 0


# Common account name translations (Chinese → Russian)
ACCOUNT_NAMES_RU = {
    "库存现金": "Касса",
    "银行存款": "Расчётные счета",
    "对公户": "Расчётный счёт юрлица",
    "稠州银行": "Банк Чоучжоу",
    "应收账款": "Дебиторская задолженность",
    "预付账款": "Авансы выданные",
    "其他应收款": "Прочая дебиторская задолженность",
    "库存商品": "Товары на складе",
    "固定资产": "Основные средства",
    "仓库设备": "Складское оборудование",
    "制冷设备": "Холодильное оборудование",
    "应付账款": "Кредиторская задолженность",
    "预收账款": "Авансы полученные",
    "预收货款": "Авансы за товар",
    "应付职工薪酬": "Задолженность по оплате труда",
    "应交税费": "Задолженность по налогам",
    "其他应付款": "Прочая кредиторская задолженность",
    "实收资本": "Уставный капитал",
    "本年利润": "Прибыль текущего года",
    "主营业务收入": "Выручка",
    "主营业务成本": "Себестоимость",
    "销售费用": "Коммерческие расходы",
    "管理费用": "Управленческие расходы",
    "财务费用": "Финансовые расходы",
    "展览费": "Выставочные расходы",
    "仓库租金": "Аренда склада",
    "仓库支出": "Складские расходы",
    "工资": "Зарплата",
    "办公室租金": "Аренда офиса",
}


def _clean_code(raw: str) -> str:
    return str(raw).strip()


def _clean_name(raw: str) -> str:
    return str(raw).strip()


def _to_float(val) -> float:
    if val is None or val == "":
        return 0.0
    try:
        return float(val)
    except (ValueError, TypeError):
        return 0.0


def parse_osv_xls(filepath: str) -> dict:
    """
    Parse 科目余额表 (Trial Balance / OSV) from .xls file.
    Returns structured dict with company, period, and account lines.
    """
    wb = xlrd.open_workbook(filepath)
    sheet = wb.sheet_by_index(0)

    company = ""
    period = ""
    unit = "元"

    # Header parsing
    for r in range(min(5, sheet.nrows)):
        for c in range(min(10, sheet.ncols)):
            val = str(sheet.cell_value(r, c))
            if "编制单位" in val:
                company = val.replace("编制单位：", "").replace("编制单位:", "").strip()
            if "年" in val and "月" in val:
                period = val.strip()
            if "单位" in val:
                unit = val.replace("单位：", "").replace("单位:", "").strip()

    accounts: list[AccountLine] = []
    data_started = False

    for r in range(sheet.nrows):
        code_raw = sheet.cell_value(r, 0)
        name_raw = sheet.cell_value(r, 1)

        code = _clean_code(code_raw)
        name = _clean_name(name_raw)

        # Skip header rows
        if code in ("科目编码", "") or name in ("科目名称", "合  计", "合计"):
            if name in ("合  计", "合计"):
                break
            continue

        # Detect data start
        if re.match(r"^\d{4}", code) or (code.startswith("  ") and re.search(r"\d", code)):
            data_started = True

        if not data_started:
            continue

        level = 0
        if code.startswith("  ") or code.startswith("\t"):
            level = 1
            code = code.strip()

        line = AccountLine(
            code=code,
            name=name,
            name_ru=ACCOUNT_NAMES_RU.get(name, ""),
            opening_debit=_to_float(sheet.cell_value(r, 2)),
            opening_credit=_to_float(sheet.cell_value(r, 3)),
            period_debit=_to_float(sheet.cell_value(r, 4)),
            period_credit=_to_float(sheet.cell_value(r, 5)),
            ytd_debit=_to_float(sheet.cell_value(r, 6)),
            ytd_credit=_to_float(sheet.cell_value(r, 7)),
            closing_debit=_to_float(sheet.cell_value(r, 8)),
            closing_credit=_to_float(sheet.cell_value(r, 9)),
            level=level,
        )
        accounts.append(line)

    return {
        "type": "osv",
        "company": company,
        "period": period,
        "unit": unit,
        "accounts": accounts,
        "source_file": filepath,
    }


def parse_balance_xls(filepath: str) -> dict:
    """
    Parse 资产负债表 (Balance Sheet) from .xls file (会小企01表).
    """
    wb = xlrd.open_workbook(filepath)
    sheet = wb.sheet_by_index(0)

    company = ""
    date = ""
    unit = "元"

    for r in range(min(6, sheet.nrows)):
        for c in range(min(8, sheet.ncols)):
            val = str(sheet.cell_value(r, c))
            if "编制单位" in val:
                company = val.replace("编制单位：", "").replace("编制单位:", "").strip()
            if re.search(r"\d{4}-\d{2}-\d{2}", val):
                date = val.strip()
            if "单位" in val:
                unit = val.replace("单位：", "").replace("单位:", "").strip()

    # Key items we care about (by Chinese name)
    KEY_ITEMS = {
        "货币资金": "cash",
        "应收账款": "receivables",
        "预付账款": "prepayments",
        "其他应收款": "other_receivables",
        "存货": "inventory",
        "固定资产账面价值": "fixed_assets",
        "固定资产原价": "fixed_assets_gross",
        "资产合计": "total_assets",
        "应付账款": "payables",
        "预收账款": "advances_received",
        "其他应付款": "other_payables",
        "应交税费": "taxes_payable",
        "流动负债合计": "total_current_liabilities",
        "负债合计": "total_liabilities",
        "实收资本（或股本）": "paid_in_capital",
        "未分配利润": "retained_earnings",
        "所有者权益（或股东权益）合计": "total_equity",
        "负债和所有者权益（或股东权益）": "total_liab_equity",
    }

    result = {
        "type": "balance",
        "company": company,
        "date": date,
        "unit": unit,
        "items": {},
        "source_file": filepath,
    }

    for r in range(sheet.nrows):
        name = _clean_name(sheet.cell_value(r, 0))
        # Also check column 4 (right side of balance sheet)
        name_right = _clean_name(sheet.cell_value(r, 4)) if sheet.ncols > 4 else ""

        for cn_name, key in KEY_ITEMS.items():
            if cn_name in name:
                # Left side: ending balance is usually column 2
                val = _to_float(sheet.cell_value(r, 2))
                result["items"][key] = val
            if cn_name in name_right:
                val = _to_float(sheet.cell_value(r, 6)) if sheet.ncols > 6 else 0.0
                result["items"][key] = val

    return result


def get_account(osv: dict, code: str) -> Optional[AccountLine]:
    """Find account by exact code."""
    for acc in osv["accounts"]:
        if acc.code == code:
            return acc
    return None


def get_accounts_by_prefix(osv: dict, prefix: str) -> list[AccountLine]:
    return [a for a in osv["accounts"] if a.code.startswith(prefix)]
