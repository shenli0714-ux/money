"""Apify Store Revenue Tracker for Engine #2 (US FDA Drug Intelligence API).

Queries Apify REST API v2 using APIFY_API_TOKEN to aggregate past-24h and
month-to-date (MTD) external paid runs, output dataset items, and estimated
developer net revenue for `oblong_jabuticaba/fda-drug-intelligence-actor`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

APIFY_API_BASE = "https://api.apify.com/v2"
DEFAULT_ACTOR_SLUG = "oblong_jabuticaba/fda-drug-intelligence-actor"

# Default Pay-Per-Event pricing ($3.00 / 1,000 results + $0.005 / run)
DEFAULT_START_PRICE_USD = 0.005
DEFAULT_ITEM_PRICE_USD = 0.003  # $3.00 / 1,000 results
DEFAULT_APIFY_MARGIN = 0.20     # 20% Apify Store commission
COMPUTE_UNIT_COST_USD = 0.30    # ~$0.30 per Compute Unit platform cost


@dataclass
class WindowStats:
    paid_runs: int = 0
    dataset_items: int = 0
    gross_usd: float = 0.0
    net_usd: float = 0.0


@dataclass
class ApifyRevenueReport:
    actor_slug: str
    last_24h: WindowStats
    mtd: WindowStats
    all_time_net_usd: float = 0.0
    store_total_runs: int = 0
    store_total_users: int = 0
    token_configured: bool = False
    warning: str | None = None


def _normalize_actor_id(slug_or_id: str) -> str:
    """Convert `username/actor-name` to Apify API path format `username~actor-name`."""
    cleaned = (slug_or_id or DEFAULT_ACTOR_SLUG).strip().strip("/")
    return cleaned.replace("/", "~")


def _parse_iso_utc(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None


def _extract_pricing(actor_data: dict[str, Any]) -> tuple[float, float, float]:
    """Extract (start_price_usd, item_price_usd, apify_margin) from Actor pricingInfos."""
    pricing_infos = actor_data.get("pricingInfos") or []
    if not isinstance(pricing_infos, list) or not pricing_infos:
        return DEFAULT_START_PRICE_USD, DEFAULT_ITEM_PRICE_USD, DEFAULT_APIFY_MARGIN

    latest = pricing_infos[-1] if isinstance(pricing_infos[-1], dict) else {}
    margin = float(latest.get("apifyMarginPercentage") or DEFAULT_APIFY_MARGIN)
    events = (
        (latest.get("pricingPerEvent") or {}).get("actorChargeEvents") or {}
    )
    start_price = float(
        (events.get("apify-actor-start") or {}).get("eventPriceUsd")
        or DEFAULT_START_PRICE_USD
    )
    item_price = float(
        (events.get("apify-default-dataset-item") or {}).get("eventPriceUsd")
        or DEFAULT_ITEM_PRICE_USD
    )
    return start_price, item_price, margin


def _fetch_dataset_item_count(
    session: requests.Session,
    dataset_id: str,
    timeout: int = 12,
) -> int:
    if not dataset_id:
        return 0
    try:
        resp = session.get(f"{APIFY_API_BASE}/datasets/{dataset_id}", timeout=timeout)
        if resp.status_code == 200:
            data = resp.json().get("data") or {}
            return int(data.get("itemCount") or 0)
    except requests.RequestException:
        pass
    return 0


def _evaluate_run(
    session: requests.Session,
    run_summary: dict[str, Any],
    owner_user_id: str | None,
    start_price: float,
    item_price: float,
    margin: float,
    need_detail: bool = True,
    timeout: int = 12,
) -> tuple[bool, int, float, float]:
    """Evaluate a single run and return (is_external_paid, dataset_items, gross_usd, net_usd)."""
    run = run_summary
    run_id = str(run_summary.get("id") or "")

    # Fetch full run detail when summary lacks billing/event breakdowns
    if need_detail and run_id and "accountedChargedEventCounts" not in run_summary:
        try:
            resp = session.get(f"{APIFY_API_BASE}/actor-runs/{run_id}", timeout=timeout)
            if resp.status_code == 200:
                detail = resp.json().get("data")
                if isinstance(detail, dict):
                    run = detail
        except requests.RequestException:
            pass

    run_user_id = str(run.get("userId") or "")
    usage_total_usd = float(run.get("usageTotalUsd") or 0.0)

    event_usage = run.get("eventUsage") if isinstance(run.get("eventUsage"), dict) else {}
    event_usage_usd = sum(
        float((ev or {}).get("eventTotalUsd") or 0.0)
        for ev in event_usage.values()
        if isinstance(ev, dict)
    )

    accounted_counts = (
        run.get("accountedChargedEventCounts")
        if isinstance(run.get("accountedChargedEventCounts"), dict)
        else {}
    )
    accounted_total_events = sum(int(v or 0) for v in accounted_counts.values())

    charged_counts = (
        run.get("chargedEventCounts")
        if isinstance(run.get("chargedEventCounts"), dict)
        else {}
    )

    is_external_user = bool(owner_user_id and run_user_id and run_user_id != owner_user_id)
    is_billed_run = (usage_total_usd > 0.0) or (event_usage_usd > 0.0) or (accounted_total_events > 0)
    is_paid = is_external_user or is_billed_run

    if not is_paid:
        return False, 0, 0.0, 0.0

    # Determine output dataset item count
    if "apify-default-dataset-item" in accounted_counts and accounted_total_events > 0:
        items = int(accounted_counts.get("apify-default-dataset-item") or 0)
    elif "apify-default-dataset-item" in charged_counts:
        items = int(charged_counts.get("apify-default-dataset-item") or 0)
    else:
        ds_id = str(run.get("defaultDatasetId") or "")
        items = _fetch_dataset_item_count(session, ds_id, timeout=timeout)

    # Priority 1: Direct API billed USD if positive
    if event_usage_usd > 0.0:
        gross_usd = event_usage_usd
    elif usage_total_usd > 0.0:
        gross_usd = usage_total_usd
    elif accounted_total_events > 0:
        starts = int(accounted_counts.get("apify-actor-start") or 1)
        gross_usd = starts * start_price + items * item_price
    else:
        # Fallback estimation: $0.005 / run + $3.00 / 1,000 results
        gross_usd = start_price + items * item_price

    # Deduct 20% Apify Store margin and platform Compute Unit cost
    stats = run.get("stats") if isinstance(run.get("stats"), dict) else {}
    compute_units = float(stats.get("computeUnits") or 0.002)
    compute_cost_usd = compute_units * COMPUTE_UNIT_COST_USD
    net_usd = max(0.0, gross_usd * (1.0 - margin) - compute_cost_usd)

    return True, items, gross_usd, net_usd


def fetch_apify_fda_revenue(
    api_token: str,
    actor_slug: str = DEFAULT_ACTOR_SLUG,
    now_utc: datetime | None = None,
    timeout: int = 15,
) -> ApifyRevenueReport:
    """Fetch 24h, month-to-date, and all-time Apify Store revenue metrics for the FDA Actor."""
    token = (api_token or "").strip()
    actor_api_id = _normalize_actor_id(actor_slug)
    ref_now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    cutoff_24h = ref_now - timedelta(hours=24)
    # Use Taiwan month boundary (UTC+8) to align with Daily War Room report dates
    tw_tz = timezone(timedelta(hours=8))
    now_tw = ref_now.astimezone(tw_tz)
    month_start_utc = datetime(now_tw.year, now_tw.month, 1, tzinfo=tw_tz).astimezone(timezone.utc)

    report = ApifyRevenueReport(
        actor_slug=actor_slug,
        last_24h=WindowStats(),
        mtd=WindowStats(),
        token_configured=bool(token),
    )

    session = requests.Session()
    session.headers.update({"Accept": "application/json"})
    if token:
        session.headers["Authorization"] = f"Bearer {token}"

    # 1. Fetch Actor public/authenticated metadata & pricing
    actor_data: dict[str, Any] = {}
    try:
        actor_resp = session.get(f"{APIFY_API_BASE}/acts/{actor_api_id}", timeout=timeout)
        if actor_resp.status_code == 200:
            actor_data = actor_resp.json().get("data") or {}
            stats = actor_data.get("stats") or {}
            report.store_total_runs = int(stats.get("totalRuns") or 0)
            report.store_total_users = int(stats.get("totalUsers") or 0)
        else:
            report.warning = f"Apify Actor 查詢回傳 HTTP {actor_resp.status_code}"
    except requests.RequestException as exc:
        report.warning = f"Apify Actor 資訊連線失敗（{exc}）"
        return report

    if not token:
        report.warning = "未設定 APIFY_API_TOKEN，Apify 即時收益以 US$0.00 計（僅顯示公開 Store 統計）"
        return report

    start_price, item_price, margin = _extract_pricing(actor_data)

    # 2. Identify token owner userId to filter out self-test runs
    owner_user_id: str | None = None
    try:
        me_resp = session.get(f"{APIFY_API_BASE}/users/me", timeout=timeout)
        if me_resp.status_code == 401:
            report.warning = "APIFY_API_TOKEN 驗證失敗（401 Unauthorized），請檢查 Token 是否有效"
            return report
        if me_resp.status_code == 200:
            owner_user_id = str((me_resp.json().get("data") or {}).get("id") or "") or None
    except requests.RequestException as exc:
        report.warning = f"Apify 帳號驗證連線失敗（{exc}）"
        return report

    # 3. Fetch Actor runs (newest first) from both Actor runs endpoint and account actor-runs
    runs_by_id: dict[str, dict[str, Any]] = {}
    target_act_id = str(actor_data.get("id") or "")

    for url, params in (
        (f"{APIFY_API_BASE}/acts/{actor_api_id}/runs", {"desc": 1, "limit": 1000}),
        (f"{APIFY_API_BASE}/actor-runs", {"desc": 1, "limit": 1000}),
    ):
        try:
            resp = session.get(url, params=params, timeout=timeout)
            if resp.status_code == 200:
                items = (resp.json().get("data") or {}).get("items") or []
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    if target_act_id and item.get("actId") and item.get("actId") != target_act_id:
                        continue
                    rid = str(item.get("id") or "")
                    if rid and rid not in runs_by_id:
                        runs_by_id[rid] = item
        except requests.RequestException:
            continue

    # 4. Aggregate paid runs across 24h, Month-to-Date, and All-Time
    all_time_net = 0.0
    for run_summary in runs_by_id.values():
        status = str(run_summary.get("status") or "").upper()
        if status not in {"SUCCEEDED", "RUNNING", "TIMED-OUT", "ABORTED"}:
            continue

        started_at = _parse_iso_utc(run_summary.get("startedAt"))
        in_24h = bool(started_at and started_at >= cutoff_24h)
        in_mtd = bool(started_at and started_at >= month_start_utc)

        is_paid, items, gross_usd, net_usd = _evaluate_run(
            session=session,
            run_summary=run_summary,
            owner_user_id=owner_user_id,
            start_price=start_price,
            item_price=item_price,
            margin=margin,
            need_detail=(in_24h or in_mtd or len(runs_by_id) <= 100),
            timeout=timeout,
        )
        if not is_paid:
            continue

        all_time_net += net_usd
        if in_mtd:
            report.mtd.paid_runs += 1
            report.mtd.dataset_items += items
            report.mtd.gross_usd = round(report.mtd.gross_usd + gross_usd, 4)
            report.mtd.net_usd = round(report.mtd.net_usd + net_usd, 4)
        if in_24h:
            report.last_24h.paid_runs += 1
            report.last_24h.dataset_items += items
            report.last_24h.gross_usd = round(report.last_24h.gross_usd + gross_usd, 4)
            report.last_24h.net_usd = round(report.last_24h.net_usd + net_usd, 4)

    report.all_time_net_usd = round(all_time_net, 4)
    return report
