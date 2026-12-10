"""Module B: High-Win-Rate USD Bounty Radar (高勝率美金賞金雷達).

Polls Superteam Earn and Algora (tRPC + GitHub open bounty fallback),
filters by reward threshold and currency, deduplicates via data/seen_bounties.json,
optionally summarizes with Gemini Flash into Traditional Chinese, and pushes
Discord Embeds to DISCORD_BOUNTY_WEBHOOK.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import time
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

TAIPEI_TZ = timezone(timedelta(hours=8))
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SEEN_PATH = PROJECT_ROOT / "data" / "seen_bounties.json"

SUPERTEAM_LISTINGS_URL = "https://earn.superteam.fun/api/listings/"
SUPERTEAM_AGENT_URL = "https://earn.superteam.fun/api/agents/listings/live"
SUPERTEAM_DETAIL_URL = "https://earn.superteam.fun/api/listings/details/{slug}"
SUPERTEAM_MIN_USD = 150.0
SUPERTEAM_USD_TOKENS = {"USDC", "USD", "USDG", "USDT", "PYUSD"}

ALGORA_TRPC_URL = "https://algora.io/api/trpc/bounty.list"
GITHUB_SEARCH_URL = "https://api.github.com/search/issues"
ALGORA_MIN_USD = 100.0

USER_AGENT = "ultra-revenue-radar/1.0 (+https://github.com)"


@dataclass
class Bounty:
    uid: str
    platform: str
    title: str
    url: str
    reward_usd: float
    currency: str
    deadline: str
    description: str
    agent_access: str | None = None
    sponsor: str | None = None
    submissions: int | None = None

    @property
    def display_title(self) -> str:
        prefix = ""
        if self.agent_access in {"AGENT_ALLOWED", "AGENT_ONLY"}:
            prefix = "[AI AGENT 開放] "
        return f"{prefix}{self.title}"


def strip_html(raw: str) -> str:
    """Convert HTML or markdown-heavy text into clean single-spaced plain text."""
    if not raw:
        return ""
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def format_deadline(iso_str: str | None) -> str:
    """Format ISO-8601 deadline string into Taiwan time (UTC+8)."""
    if not iso_str:
        return "未指定（依頁面為準）"
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        dt_tw = dt.astimezone(TAIPEI_TZ)
        return dt_tw.strftime("%Y-%m-%d %H:%M (台灣時間)")
    except Exception:
        return str(iso_str)


def fetch_superteam_description(slug: str, timeout: int = 12) -> str:
    """Fetch full description for an unseen Superteam listing."""
    if not slug:
        return ""
    try:
        resp = requests.get(
            SUPERTEAM_DETAIL_URL.format(slug=slug),
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
        )
        if resp.status_code == 200:
            data = resp.json()
            return strip_html(data.get("description") or "")
    except Exception:
        pass
    return ""


def fetch_superteam_bounties(timeout: int = 15) -> list[Bounty]:
    """Fetch open USDC/USD bounties >= $250 from Superteam Earn."""
    raw_items: list[dict[str, Any]] = []

    # 1. Optional authenticated Agent API if key is configured
    agent_key = os.getenv("SUPERTEAM_AGENT_API_KEY", "").strip()
    if agent_key:
        try:
            resp = requests.get(
                SUPERTEAM_AGENT_URL,
                headers={"Authorization": f"Bearer {agent_key}", "User-Agent": USER_AGENT},
                timeout=timeout,
            )
            if resp.status_code == 200:
                payload = resp.json()
                if isinstance(payload, list):
                    raw_items.extend(payload)
                elif isinstance(payload, dict) and isinstance(payload.get("data"), list):
                    raw_items.extend(payload["data"])
        except Exception as exc:
            print(f"[WARN] Superteam Agent API 讀取失敗：{exc}", file=sys.stderr)

    # 2. Public listings API (verified live, includes agentAccess field)
    try:
        resp = requests.get(
            SUPERTEAM_LISTINGS_URL,
            params={"take": 50},
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
        )
        resp.raise_for_status()
        public_items = resp.json()
        if isinstance(public_items, list):
            raw_items.extend(public_items)
    except Exception as exc:
        print(f"[WARN] Superteam Earn 公開端點抓取失敗：{exc}", file=sys.stderr)
        return []

    seen_local: set[str] = set()
    bounties: list[Bounty] = []

    for item in raw_items:
        item_id = str(item.get("id") or "").strip()
        if not item_id or item_id in seen_local:
            continue
        seen_local.add(item_id)

        status = str(item.get("status") or "").upper()
        if status and status != "OPEN":
            continue
        if item.get("isWinnersAnnounced"):
            continue

        token = str(item.get("token") or "").upper().strip()
        if token not in SUPERTEAM_USD_TOKENS:
            continue

        reward = item.get("rewardAmount")
        if reward is None:
            reward = item.get("maxRewardAsk") or item.get("minRewardAsk") or 0
        try:
            reward_val = float(reward)
        except (TypeError, ValueError):
            continue

        if reward_val < SUPERTEAM_MIN_USD:
            continue

        slug = str(item.get("slug") or "").strip()
        listing_url = (
            f"https://earn.superteam.fun/listing/{slug}"
            if slug
            else "https://earn.superteam.fun/"
        )
        sponsor = (item.get("sponsor") or {}).get("name")
        agent_access = item.get("agentAccess")
        sub_cnt = (item.get("_count") or {}).get("Submission")

        bounties.append(
            Bounty(
                uid=f"superteam:{item_id}",
                platform="Superteam Earn",
                title=str(item.get("title") or "Untitled Superteam Bounty").strip(),
                url=listing_url,
                reward_usd=round(reward_val, 2),
                currency=token,
                deadline=format_deadline(item.get("deadline")),
                description=strip_html(item.get("description") or ""),
                agent_access=str(agent_access).upper() if agent_access else None,
                sponsor=str(sponsor) if sponsor else None,
                submissions=int(sub_cnt) if isinstance(sub_cnt, int) else None,
            )
        )

    return bounties


def extract_usd_amount(text: str) -> float | None:
    """Extract highest plausible USD bounty amount from text (e.g. $150, [$1,200], US$250)."""
    if not text:
        return None
    matches = re.findall(r"(?:US)?\$\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)", text, flags=re.I)
    amounts: list[float] = []
    for m in matches:
        try:
            val = float(m.replace(",", ""))
            # Ignore absurdly huge numbers (e.g., valuations like $1,500,000,000)
            if 1.0 <= val <= 100_000.0:
                amounts.append(val)
        except ValueError:
            continue
    return max(amounts) if amounts else None


def fetch_algora_bounties(timeout: int = 15) -> list[Bounty]:
    """Fetch open GitHub bounties >= $100 USD from Algora (tRPC primary + GitHub Search fallback)."""
    bounties: list[Bounty] = []
    seen_local: set[str] = set()

    # Tier 1: Algora tRPC public endpoint
    try:
        trpc_input = urllib.parse.quote(json.dumps({"0": {"json": {"status": "open"}}}))
        resp = requests.get(
            f"{ALGORA_TRPC_URL}?batch=1&input={trpc_input}",
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
        )
        if resp.status_code == 200:
            data = resp.json()
            items = (
                data[0].get("result", {}).get("data", {}).get("json", {}).get("items", [])
                if isinstance(data, list) and data
                else []
            )
            for item in items:
                raw_id = str(item.get("id") or "")
                raw_amt = item.get("reward_amount") or item.get("amount") or 0
                try:
                    # Algora tRPC often stores reward_amount in cents (e.g. 50000 = $500)
                    amt = float(raw_amt)
                    if amt >= 10000 and str(item.get("reward_formatted", "")).startswith("$"):
                        amt = amt / 100.0
                except (TypeError, ValueError):
                    continue
                if amt < ALGORA_MIN_USD:
                    continue
                task = item.get("task") or {}
                url = task.get("url") or item.get("url") or "https://algora.io/"
                title = task.get("title") or item.get("title") or "Algora Bounty"
                uid = f"algora:{raw_id or url}"
                if uid in seen_local:
                    continue
                seen_local.add(uid)
                bounties.append(
                    Bounty(
                        uid=uid,
                        platform="Algora",
                        title=str(title).strip(),
                        url=str(url),
                        reward_usd=round(amt, 2),
                        currency="USD",
                        deadline="依 GitHub Issue 為準",
                        description=strip_html(str(task.get("body") or "")),
                        sponsor=str(task.get("repo_owner") or ""),
                    )
                )
    except Exception as exc:
        print(f"[WARN] Algora tRPC 端點查詢失敗，改用 GitHub 來源：{exc}", file=sys.stderr)

    # Tier 2: GitHub Search API for active Algora bounties (reliable when algora.io/bounties is unavailable)
    if not bounties:
        gh_headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.github+json",
        }
        gh_token = os.getenv("GITHUB_TOKEN", "").strip()
        if gh_token:
            gh_headers["Authorization"] = f"Bearer {gh_token}"

        try:
            resp = requests.get(
                GITHUB_SEARCH_URL,
                params={
                    "q": 'is:issue is:open "algora.io" "bounty" -user:zhangjiayang6835-cyber -user:IES-BoilerRoom -user:SecureBananaLabs -user:UnsafeLabs -user:limitlessprojects',
                    "sort": "updated",
                    "order": "desc",
                    "per_page": 20,
                },
                headers=gh_headers,
                timeout=timeout,
            )
            resp.raise_for_status()
            items = resp.json().get("items", [])
            for item in items:
                title = str(item.get("title") or "").strip()
                body = str(item.get("body") or "")
                amount = extract_usd_amount(title) or extract_usd_amount(body[:1200])
                if amount is None or amount < ALGORA_MIN_USD:
                    continue
                issue_id = str(item.get("id") or item.get("html_url"))
                uid = f"algora:gh:{issue_id}"
                if uid in seen_local:
                    continue
                seen_local.add(uid)
                repo_url = str(item.get("repository_url") or "")
                repo_name = "/".join(repo_url.rstrip("/").split("/")[-2:]) if repo_url else ""
                bounties.append(
                    Bounty(
                        uid=uid,
                        platform="Algora (GitHub)",
                        title=title,
                        url=str(item.get("html_url") or ""),
                        reward_usd=round(amount, 2),
                        currency="USD",
                        deadline="依 GitHub Issue 為準",
                        description=strip_html(body),
                        sponsor=repo_name or None,
                    )
                )
        except Exception as exc:
            print(f"[WARN] Algora GitHub 賞金查詢失敗：{exc}", file=sys.stderr)

    return bounties


def summarize_bounty(bounty: Bounty, gemini_api_key: str) -> str:
    """Summarize bounty into 3-line Traditional Chinese via Gemini Flash, or clean English fallback."""
    plain_desc = bounty.description.strip()
    if not plain_desc and bounty.platform == "Superteam Earn":
        slug = bounty.url.rstrip("/").split("/")[-1]
        plain_desc = fetch_superteam_description(slug)

    fallback = (
        plain_desc[:260] + ("..." if len(plain_desc) > 260 else "")
        if plain_desc
        else f"{bounty.title}（詳見任務頁面說明）"
    )

    if not gemini_api_key:
        return fallback

    prompt = (
        "請將以下英文賞金任務濃縮成 3 行繁體中文重點（不要多餘前言或 Markdown 標題）：\n"
        "1) 一句話要做什麼：\n"
        "2) 交付形式與難度評估：\n"
        "3) 預估開發耗時：\n\n"
        f"任務標題：{bounty.title}\n"
        f"平台：{bounty.platform}\n"
        f"獎金：{bounty.reward_usd:,.2f} {bounty.currency}\n"
        f"任務描述：{plain_desc[:3000] or '（無詳細描述，請依標題判斷）'}"
    )

    try:
        from google import genai

        client = genai.Client(api_key=gemini_api_key)
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
        )
        text = (response.text or "").strip()
        if text:
            return text[:1000]
    except Exception as exc:
        print(f"[WARN] Gemini 摘要失敗，改用英文摘要（{exc}）", file=sys.stderr)

    return fallback


def load_seen_ids(path: Path = SEEN_PATH) -> list[str]:
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8-sig") as f:
            data = json.load(f)
        if isinstance(data, list):
            return [str(x) for x in data]
    except Exception as exc:
        print(f"[WARN] 讀取 seen_bounties.json 失敗：{exc}", file=sys.stderr)
    return []


def save_seen_ids(seen_ids: list[str], path: Path = SEEN_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(seen_ids, f, ensure_ascii=False, indent=2)
        f.write("\n")


def build_bounty_embed(bounty: Bounty, summary: str) -> dict[str, Any]:
    """Build Discord Embed payload for a single bounty."""
    color = 0x8B5CF6 if "Superteam" in bounty.platform else 0x10B981
    if bounty.agent_access in {"AGENT_ALLOWED", "AGENT_ONLY"}:
        color = 0xF59E0B  # Highlight AI Agent-eligible bounties in gold

    reward_text = f"**{bounty.reward_usd:,.2f} {bounty.currency}**"
    fields = [
        {"name": "🏷️ 平台", "value": bounty.platform, "inline": True},
        {"name": "💵 獎金總池", "value": reward_text, "inline": True},
        {"name": "⏰ 截止時間", "value": bounty.deadline, "inline": True},
        {"name": "📝 任務重點摘要", "value": summary[:1024], "inline": False},
        {"name": "🔗 直達連結", "value": f"[前往任務頁面]({bounty.url})", "inline": False},
    ]

    if bounty.sponsor:
        fields.insert(1, {"name": "🏢 發佈方", "value": bounty.sponsor, "inline": True})
    if bounty.submissions is not None:
        fields.insert(3, {"name": "📊 目前提交數", "value": f"{bounty.submissions} 件", "inline": True})

    now_tw = datetime.now(TAIPEI_TZ).strftime("%Y-%m-%d %H:%M")
    return {
        "embeds": [
            {
                "title": bounty.display_title[:256],
                "url": bounty.url,
                "color": color,
                "fields": fields,
                "footer": {"text": f"美金賞金雷達 • {now_tw} (台灣時間)"},
            }
        ]
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="高勝率美金賞金雷達")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="僅抓取、過濾並印出新賞金預覽，不發送 Discord Webhook 也不寫入 seen_bounties.json",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=10,
        help="單次最多推播筆數（預設 10，避免首次啟動洗版）",
    )
    args = parser.parse_args()

    load_dotenv(PROJECT_ROOT / ".env")

    webhook_url = os.getenv("DISCORD_BOUNTY_WEBHOOK", "").strip()
    gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip()

    seen_list = load_seen_ids()
    seen_set = set(seen_list)

    all_bounties: list[Bounty] = []
    st_bounties = fetch_superteam_bounties()
    al_bounties = fetch_algora_bounties()
    all_bounties.extend(st_bounties)
    all_bounties.extend(al_bounties)

    print(
        f"[INFO] 巡邏完成：Superteam 符合條件 {len(st_bounties)} 筆，"
        f"Algora 符合條件 {len(al_bounties)} 筆。"
    )

    new_bounties = [b for b in all_bounties if b.uid not in seen_set]
    if not new_bounties:
        print("[INFO] 本次無全新賞金，靜默結束。")
        return 0

    # Sort highest reward first
    new_bounties.sort(key=lambda b: b.reward_usd, reverse=True)
    to_process = new_bounties[: max(1, args.limit)]

    if args.dry_run:
        print(f"[DRY-RUN] 發現 {len(new_bounties)} 筆新賞金，預覽前 {len(to_process)} 筆：")
        for b in to_process:
            summary = summarize_bounty(b, gemini_api_key="")
            embed = build_bounty_embed(b, summary)
            print("-" * 60)
            print(f"UID     : {b.uid}")
            print(f"Title   : {embed['embeds'][0]['title']}")
            print(f"Platform: {b.platform} | Reward: {b.reward_usd:,.2f} {b.currency}")
            print(f"URL     : {b.url}")
            print(f"Summary : {summary[:160]}")
        return 0

    if not webhook_url:
        print("[ERROR] 未設定 DISCORD_BOUNTY_WEBHOOK 環境變數。", file=sys.stderr)
        return 1

    sent_count = 0
    for b in to_process:
        summary = summarize_bounty(b, gemini_api_key=gemini_api_key)
        payload = build_bounty_embed(b, summary)
        try:
            resp = requests.post(webhook_url, json=payload, timeout=15)
            resp.raise_for_status()
            seen_list.append(b.uid)
            seen_set.add(b.uid)
            sent_count += 1
            time.sleep(0.6)
        except Exception as exc:
            print(f"[ERROR] 推播 {b.uid} 失敗：{exc}", file=sys.stderr)

    if sent_count > 0:
        save_seen_ids(seen_list)
        print(f"[OK] 成功推播 {sent_count} 筆新賞金並更新 data/seen_bounties.json。")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
