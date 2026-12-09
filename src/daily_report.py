"""Module 0: Daily Revenue War Room (0 號戰情室日報).

Queries read-only Solana mainnet USDC balance, fetches live Apify Store
revenue metrics for Engine #2 (`oblong_jabuticaba/fda-drug-intelligence-actor`),
fetches Gumroad Sales API metrics for Engine #4 (GMP Reactor Validation Suite),
merges with data/ledger.json, calculates 3-month Gemini Ultra upgrade progress
bars (US$375 ~ US$750), and posts a Discord Embed.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

from apify_revenue import (  # noqa: E402
    DEFAULT_ACTOR_SLUG,
    ApifyRevenueReport,
    fetch_apify_fda_revenue,
)
from gumroad_revenue import (  # noqa: E402
    GumroadRevenueReport,
    fetch_gumroad_revenue,
)

SOLANA_RPC_URL = "https://api.mainnet-beta.solana.com"
USDC_MINT_ADDRESS = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"

TARGET_1_USD = 375.0  # 3 個月 Gemini Ultra 優惠解鎖線
TARGET_2_USD = 750.0  # 3 個月 Gemini Ultra 原價安全線

TAIPEI_TZ = timezone(timedelta(hours=8))
LEDGER_PATH = PROJECT_ROOT / "data" / "ledger.json"


def fetch_solana_usdc_balance(wallet_address: str, timeout: int = 15) -> tuple[float, str | None]:
    """Query native SPL USDC balance for a Solana wallet via public RPC.

    Returns (balance_usd, warning_message). Never raises on empty account or RPC error.
    """
    wallet = (wallet_address or "").strip()
    if not wallet or wallet == "YourSolanaPublicKeyAddressHere":
        return 0.0, "未設定 SOLANA_WALLET_ADDRESS，鏈上餘額以 0.00 計"

    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "getTokenAccountsByOwner",
        "params": [
            wallet,
            {"mint": USDC_MINT_ADDRESS},
            {"encoding": "jsonParsed"},
        ],
    }

    try:
        resp = requests.post(
            SOLANA_RPC_URL,
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=timeout,
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        return 0.0, f"Solana RPC 查詢失敗，安全回傳 0.00（{exc}）"

    if "error" in data:
        err_msg = data["error"].get("message", str(data["error"]))
        return 0.0, f"Solana RPC 回傳錯誤，安全回傳 0.00（{err_msg}）"

    accounts = data.get("result", {}).get("value", [])
    if not accounts:
        return 0.0, None

    total_usdc = 0.0
    for acc in accounts:
        try:
            token_amount = acc["account"]["data"]["parsed"]["info"]["tokenAmount"]
            ui_str = token_amount.get("uiAmountString")
            if ui_str is not None:
                total_usdc += float(ui_str)
            elif token_amount.get("uiAmount") is not None:
                total_usdc += float(token_amount["uiAmount"])
        except (KeyError, TypeError, ValueError):
            continue

    return round(total_usdc, 2), None


def load_ledger(path: Path = LEDGER_PATH) -> dict[str, Any]:
    """Load data/ledger.json safely with defaults."""
    default_ledger: dict[str, Any] = {
        "whop_usd": 0.0,
        "apify_usd": 0.0,
        "other_usd": 0.0,
        "entries": [],
    }
    if not path.exists():
        return default_ledger

    try:
        with path.open("r", encoding="utf-8-sig") as f:
            raw = json.load(f)
        return {
            "whop_usd": round(float(raw.get("whop_usd", 0.0)), 2),
            "apify_usd": round(float(raw.get("apify_usd", 0.0)), 2),
            "other_usd": round(float(raw.get("other_usd", 0.0)), 2),
            "entries": raw.get("entries", []),
        }
    except Exception as exc:
        print(f"[WARN] 讀取 ledger.json 失敗，改用預設 0：{exc}", file=sys.stderr)
        return default_ledger


def render_progress_bar(current: float, target: float, width: int = 10) -> str:
    """Render a 10-block progress bar, e.g. `[████░░░░░░] 40.0%`."""
    if target <= 0:
        return f"[{'█' * width}] 100.0%"
    ratio = max(0.0, current / target)
    filled = min(width, int(round(min(ratio, 1.0) * width)))
    bar = "█" * filled + "░" * (width - filled)
    pct = ratio * 100.0
    return f"[{bar}] {pct:.1f}%"


def format_gap(current: float, target: float) -> str:
    """Format remaining USD needed to reach target."""
    diff = round(target - current, 2)
    if diff <= 0:
        return "已達標 🎉"
    return f"還差 US${diff:,.2f}"


def build_discord_payload(
    solana_usdc: float,
    ledger: dict[str, Any],
    apify_report: ApifyRevenueReport,
    gumroad_report: GumroadRevenueReport,
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    """Build Discord Webhook Embed payload."""
    whop_usd = ledger["whop_usd"]
    ledger_apify_usd = ledger["apify_usd"]
    other_usd = ledger["other_usd"]

    apify_live_usd = round(apify_report.all_time_net_usd, 2)
    apify_total_usd = round(ledger_apify_usd + apify_live_usd, 2)
    gumroad_usd = round(gumroad_report.all_time_net_usd, 2) if gumroad_report.token_configured else 0.0

    total_usd = round(solana_usdc + apify_total_usd + gumroad_usd + whop_usd + other_usd, 2)

    now_tw = datetime.now(TAIPEI_TZ)
    date_str = now_tw.strftime("%Y-%m-%d")

    bar_t1 = render_progress_bar(total_usd, TARGET_1_USD)
    gap_t1 = format_gap(total_usd, TARGET_1_USD)
    bar_t2 = render_progress_bar(total_usd, TARGET_2_USD)
    gap_t2 = format_gap(total_usd, TARGET_2_USD)

    progress_text = (
        f"**目標線 1（優惠解鎖 US${TARGET_1_USD:,.0f}）**\n"
        f"`{bar_t1}`（{gap_t1}）\n\n"
        f"**目標線 2（3 個月原價安全線 US${TARGET_2_USD:,.0f}）**\n"
        f"`{bar_t2}`（{gap_t2}）"
    )

    apify_detail_text = "\n".join(
        [
            (
                f"• **過去 24h**：{apify_report.last_24h.paid_runs} 次外部付費執行｜"
                f"{apify_report.last_24h.dataset_items:,} 筆輸出｜"
                f"預估淨收益 **US${apify_report.last_24h.net_usd:,.2f}**"
            ),
            (
                f"• **本月累計**：{apify_report.mtd.paid_runs} 次外部付費執行｜"
                f"{apify_report.mtd.dataset_items:,} 筆輸出｜"
                f"預估淨收益 **US${apify_report.mtd.net_usd:,.2f}**"
            ),
            (
                f"• **Store 公開累計**：{apify_report.store_total_users} 位用戶｜"
                f"{apify_report.store_total_runs} 次總執行"
                + (f"（另含帳本已入帳 US${ledger_apify_usd:,.2f}）" if ledger_apify_usd > 0 else "")
            ),
        ]
    )

    if gumroad_report.token_configured:
        gumroad_inline_value = f"US${gumroad_usd:,.2f}"
        gumroad_detail_text = "\n".join(
            [
                (
                    f"• **昨日戰績**：{gumroad_report.yesterday.paid_sales} 筆付費成交"
                    f"（+{gumroad_report.yesterday.free_leads} 份免費誘餌下載）｜"
                    f"淨收益 **US${gumroad_report.yesterday.net_usd:,.2f}**"
                ),
                (
                    f"• **本月累計**：{gumroad_report.mtd.paid_sales} 筆付費成交"
                    f"（+{gumroad_report.mtd.free_leads} 份免費誘餌下載）｜"
                    f"淨收益 **US${gumroad_report.mtd.net_usd:,.2f}**"
                ),
            ]
        )
    else:
        gumroad_inline_value = "Pending Setup ($0.00)"
        gumroad_detail_text = "• **狀態**：`Pending Setup ($0.00)`（設定 `GUMROAD_ACCESS_TOKEN` 後自動同步昨日與本月銷量）"

    # Color shifts from slate-blue -> gold -> emerald as milestones are reached
    if total_usd >= TARGET_2_USD:
        color = 0x10B981  # Emerald
    elif total_usd >= TARGET_1_USD:
        color = 0xF59E0B  # Amber/Gold
    else:
        color = 0x3B82F6  # Blue

    fields = [
        {"name": "💰 總計美金收益", "value": f"**US${total_usd:,.2f}**", "inline": False},
        {"name": "🪙 Superteam USDC（鏈上）", "value": f"US${solana_usdc:,.2f}", "inline": True},
        {"name": "🧬 2 號 FDA API（Apify）", "value": f"US${apify_total_usd:,.2f}", "inline": True},
        {"name": "🧪 GMP 確效套組（Gumroad）", "value": gumroad_inline_value, "inline": True},
        {"name": "🛍️ 1 號 Whop 短影音", "value": f"US${whop_usd:,.2f}", "inline": True},
        {"name": "📦 其他收益", "value": f"US${other_usd:,.2f}", "inline": True},
        {
            "name": f"📈 2 號 FDA API 營運追蹤（{apify_report.actor_slug}）",
            "value": apify_detail_text,
            "inline": False,
        },
        {
            "name": "🏭 API 搪玻璃反應槽 GMP 確效套組（Gumroad Sales）",
            "value": gumroad_detail_text,
            "inline": False,
        },
        {
            "name": "🚀 3 個月 Gemini Ultra 升級進度（US$375～US$750）",
            "value": progress_text,
            "inline": False,
        },
    ]

    active_warnings = [w for w in (warnings or []) if w]
    if active_warnings:
        fields.append(
            {"name": "⚠️ 系統提示", "value": "\n".join(f"• {w}" for w in active_warnings), "inline": False}
        )

    embed = {
        "title": f"📊 Ultra 每日收益早報｜{date_str}",
        "description": "自動彙整 Solana 鏈上 USDC、2 號 FDA API（Apify）、GMP 確效套組（Gumroad）與 Whop 美金收益，追蹤 3 個月 Gemini Ultra 升級進度。",
        "color": color,
        "fields": fields,
        "footer": {"text": f"0 號收益戰情室 • 台灣時間 {now_tw.strftime('%Y-%m-%d %H:%M')}"},
    }
    return {"embeds": [embed]}


def send_discord_webhook(webhook_url: str, payload: dict[str, Any], timeout: int = 15) -> None:
    """POST embed payload to Discord webhook."""
    resp = requests.post(webhook_url, json=payload, timeout=timeout)
    resp.raise_for_status()


def main() -> int:
    parser = argparse.ArgumentParser(description="Ultra 每日收益早報（0 號戰情室）")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="僅查詢並印出 Discord Embed JSON，不實際發送 Webhook",
    )
    parser.add_argument(
        "--wallet",
        type=str,
        default=None,
        help="覆蓋環境變數中的 SOLANA_WALLET_ADDRESS（測試用）",
    )
    args = parser.parse_args()

    load_dotenv(PROJECT_ROOT / ".env")

    wallet_address = args.wallet if args.wallet is not None else os.getenv("SOLANA_WALLET_ADDRESS", "")
    webhook_url = os.getenv("DISCORD_REPORT_WEBHOOK", "").strip()
    apify_token = os.getenv("APIFY_API_TOKEN", "").strip()
    apify_actor_slug = os.getenv("APIFY_ACTOR_SLUG", DEFAULT_ACTOR_SLUG).strip() or DEFAULT_ACTOR_SLUG
    gumroad_token = os.getenv("GUMROAD_ACCESS_TOKEN", "").strip()

    solana_usdc, sol_warning = fetch_solana_usdc_balance(wallet_address)
    apify_report = fetch_apify_fda_revenue(api_token=apify_token, actor_slug=apify_actor_slug)
    gumroad_report = fetch_gumroad_revenue(access_token=gumroad_token)
    ledger = load_ledger()

    warnings = [w for w in (sol_warning, apify_report.warning, gumroad_report.warning) if w]
    payload = build_discord_payload(
        solana_usdc,
        ledger,
        apify_report=apify_report,
        gumroad_report=gumroad_report,
        warnings=warnings,
    )

    if args.dry_run:
        print("[DRY-RUN] 每日收益早報預覽：")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if not webhook_url:
        print("[ERROR] 未設定 DISCORD_REPORT_WEBHOOK 環境變數。", file=sys.stderr)
        return 1

    try:
        send_discord_webhook(webhook_url, payload)
        print("[OK] 已成功發送每日收益早報至 Discord。")
        return 0
    except Exception as exc:
        print(f"[ERROR] 發送 Discord Webhook 失敗：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
