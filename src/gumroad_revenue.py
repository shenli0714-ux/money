"""Gumroad Sales API v2 Revenue Tracker for GMP Reactor Validation Suite.

Queries `https://api.gumroad.com/v2/sales` using optional `GUMROAD_ACCESS_TOKEN`
to aggregate Yesterday (Taiwan time), Month-to-Date (MTD), and All-Time paid sales,
free lead-magnet downloads, and net USD payout (after Gumroad fees & refunds).
If `GUMROAD_ACCESS_TOKEN` is not configured, safely reports `Pending Setup ($0.00)`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

GUMROAD_SALES_URL = "https://api.gumroad.com/v2/sales"
TAIPEI_TZ = timezone(timedelta(hours=8))


@dataclass
class GumroadWindowStats:
    paid_sales: int = 0
    free_leads: int = 0
    gross_usd: float = 0.0
    net_usd: float = 0.0


@dataclass
class GumroadRevenueReport:
    token_configured: bool
    yesterday: GumroadWindowStats
    mtd: GumroadWindowStats
    all_time_net_usd: float = 0.0
    warning: str | None = None

    @property
    def status_display(self) -> str:
        if not self.token_configured:
            return "Pending Setup ($0.00)"
        return f"US${self.all_time_net_usd:,.2f}"


def _parse_gumroad_timestamp(raw: Any) -> datetime | None:
    if not raw:
        return None
    s = str(raw).strip()
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(TAIPEI_TZ)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d %H:%M:%S %z", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(s, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(TAIPEI_TZ)
        except ValueError:
            continue
    return None


def fetch_gumroad_revenue(
    access_token: str,
    now_tw: datetime | None = None,
    max_pages: int = 15,
    timeout: int = 15,
) -> GumroadRevenueReport:
    """Fetch Yesterday, Month-to-Date, and All-Time Gumroad net USD revenue."""
    token = (access_token or "").strip()
    if not token:
        return GumroadRevenueReport(
            token_configured=False,
            yesterday=GumroadWindowStats(),
            mtd=GumroadWindowStats(),
            all_time_net_usd=0.0,
            warning=None,  # Intentionally None so unset optional secret never raises warnings
        )

    ref_tw = (now_tw or datetime.now(TAIPEI_TZ)).astimezone(TAIPEI_TZ)
    today_start_tw = datetime(ref_tw.year, ref_tw.month, ref_tw.day, tzinfo=TAIPEI_TZ)
    yesterday_start_tw = today_start_tw - timedelta(days=1)
    month_start_tw = datetime(ref_tw.year, ref_tw.month, 1, tzinfo=TAIPEI_TZ)

    report = GumroadRevenueReport(
        token_configured=True,
        yesterday=GumroadWindowStats(),
        mtd=GumroadWindowStats(),
    )

    session = requests.Session()
    session.headers.update(
        {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }
    )

    page_key: str | None = None
    all_time_net = 0.0

    for _ in range(max_pages):
        params: dict[str, Any] = {"access_token": token}
        if page_key:
            params["page_key"] = page_key

        try:
            resp = session.get(GUMROAD_SALES_URL, params=params, timeout=timeout)
            if resp.status_code == 401:
                report.warning = "GUMROAD_ACCESS_TOKEN 驗證失敗（401 Unauthorized），請確認 Access Token"
                return report
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:
            report.warning = f"Gumroad Sales API 查詢失敗，安全以 $0.00 計（{exc}）"
            return report

        if not payload.get("success", True):
            msg = payload.get("message") or "Unknown error"
            report.warning = f"Gumroad API 回傳錯誤：{msg}"
            return report

        sales = payload.get("sales") or []
        if not isinstance(sales, list) or not sales:
            break

        for sale in sales:
            if not isinstance(sale, dict):
                continue
            if sale.get("refunded") or sale.get("chargedback"):
                continue

            # Gumroad returns `price` and `gumroad_fee` in integer USD cents
            price_cents = int(sale.get("price") or 0)
            fee_cents = int(sale.get("gumroad_fee") or 0)
            refunded_cents = int(sale.get("partially_refunded_amount_cents") or 0)

            gross_usd = max(0.0, (price_cents - refunded_cents) / 100.0)
            net_usd = max(0.0, (price_cents - fee_cents - refunded_cents) / 100.0)
            is_paid = price_cents > 0

            if is_paid:
                all_time_net += net_usd

            created_tw = _parse_gumroad_timestamp(sale.get("created_at"))
            if not created_tw:
                continue

            if created_tw >= month_start_tw:
                if is_paid:
                    report.mtd.paid_sales += 1
                    report.mtd.gross_usd = round(report.mtd.gross_usd + gross_usd, 2)
                    report.mtd.net_usd = round(report.mtd.net_usd + net_usd, 2)
                else:
                    report.mtd.free_leads += 1

            if yesterday_start_tw <= created_tw < today_start_tw:
                if is_paid:
                    report.yesterday.paid_sales += 1
                    report.yesterday.gross_usd = round(report.yesterday.gross_usd + gross_usd, 2)
                    report.yesterday.net_usd = round(report.yesterday.net_usd + net_usd, 2)
                else:
                    report.yesterday.free_leads += 1

        page_key = payload.get("next_page_key")
        if not page_key:
            break

    report.all_time_net_usd = round(all_time_net, 2)
    return report
