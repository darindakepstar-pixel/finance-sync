"""
Finance Sync — prototype web app
Unified bilingual reconciliation for Amma + Yicheng
"""

import sys
from pathlib import Path

# Allow imports from project root
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.reconciliation import build_reconciliation

app = FastAPI(title="Finance Sync", version="0.1.0")

templates = Jinja2Templates(directory=str(ROOT / "templates"))

# Paths to sample files (relative to project root)
SAMPLES = ROOT / "data" / "samples"
AMMA_OSV = SAMPLES / "amma_osv_2026_10.xls"
AMMA_BALANCE = SAMPLES / "amma_balance_2026_10.xls"


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    recon = build_reconciliation(
        amma_osv_path=str(AMMA_OSV),
        amma_balance_path=str(AMMA_BALANCE),
        rate=6.7,
    )

    # Extract advances for KPI
    advances_cny = 0.0
    advances_usd = 0.0
    for line in recon.summary.lines:
        if "Авансы клиентов" in line.get("label_ru", "") or "预收账款" in line.get("label_cn", ""):
            advances_cny = line["cny"]
            advances_usd = line["usd"]
            break

    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "rate": recon.rate,
            "messages": recon.messages,
            "inflows": recon.inflows,
            "expenses_amma": recon.expenses_amma,
            "expenses_yicheng": recon.expenses_yicheng,
            "non_cash": recon.non_cash_assets,
            "cash": recon.cash_on_hand,
            "summary": recon.summary,
            "advances_cny": advances_cny,
            "advances_usd": advances_usd,
        },
    )


@app.get("/api/reconciliation")
async def api_reconciliation():
    """JSON API for the same data (useful later for frontend)."""
    recon = build_reconciliation(
        amma_osv_path=str(AMMA_OSV),
        amma_balance_path=str(AMMA_BALANCE),
        rate=6.7,
    )

    def block_to_dict(b):
        if not b:
            return None
        return {
            "id": b.id,
            "title_ru": b.title_ru,
            "title_cn": b.title_cn,
            "lines": b.lines,
            "total_cny": b.total_cny,
            "total_usd": b.total_usd,
            "note_ru": b.note_ru,
            "note_cn": b.note_cn,
            "source_docs": b.source_docs,
        }

    return {
        "period": recon.period,
        "rate": recon.rate,
        "messages": recon.messages,
        "inflows": block_to_dict(recon.inflows),
        "expenses_amma": block_to_dict(recon.expenses_amma),
        "expenses_yicheng": block_to_dict(recon.expenses_yicheng),
        "non_cash_assets": block_to_dict(recon.non_cash_assets),
        "cash_on_hand": block_to_dict(recon.cash_on_hand),
        "summary": block_to_dict(recon.summary),
    }


@app.get("/health")
async def health():
    return {"status": "ok", "version": "0.1.0"}
