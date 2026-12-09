"""Pharma Buyer Lead Radar (歐美藥廠買家雷達).

Scans r/ChemicalEngineering, r/biotech, r/pharmaceuticals, and r/QualityAssurance
every 2 hours for high-intent GMP / reactor qualification / GAMP 5 / IQ OQ threads,
deduplicates via data/seen_pharma_leads.json, drafts a pure-value reply in the voice
of a 7-year API manufacturing & C&Q engineer (naturally linking our free GitHub Pages
GMP SIA & Risk Calculator), and pushes actionable lead cards to Discord.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

TAIPEI_TZ = timezone(timedelta(hours=8))
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SEEN_LEADS_PATH = PROJECT_ROOT / "data" / "seen_pharma_leads.json"

DEFAULT_CALCULATOR_URL = "https://shenli0714-ux.github.io/money/"

TARGET_SUBREDDITS = [
    "ChemicalEngineering",
    "biotech",
    "pharmaceuticals",
    "QualityAssurance",
]

ARCTIC_SHIFT_URL = "https://arctic-shift.photon-reddit.com/api/posts/search"
PULLPUSH_URL = "https://api.pullpush.io/reddit/search/submission/"
REDDIT_RSS_TEMPLATE = "https://www.reddit.com/r/{subreddit}/new.rss"
REDDIT_JSON_TEMPLATE = "https://www.reddit.com/r/{subreddit}/new.json"

USER_AGENT = "python:gmp.pharma.lead.radar:v1.0 (by /u/shenli0714)"

# Precision regex rules mapped to readable keyword labels (word-bounded to avoid false positives)
KEYWORD_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("IQ OQ", re.compile(r"\bIQ\s*(?:/|&|,|\band\b|\s)\s*OQ\b", re.I)),
    ("URS", re.compile(r"\bURS\b|\buser\s+requirements?\s+specification\b", re.I)),
    ("GAMP 5", re.compile(r"\bGAMP\s*5\b", re.I)),
    ("21 CFR Part 11", re.compile(r"\b21\s*CFR\s*(?:Part\s*)?11\b", re.I)),
    ("reactor validation", re.compile(r"\breactor\s+(?:validation|qualification|commissioning)\b", re.I)),
    ("glass lined", re.compile(r"\bglass[\s-]+lined\b", re.I)),
    ("SIA", re.compile(r"\bSIA\b|\bsystem\s+impact\s+assessment\b", re.I)),
    ("CCA", re.compile(r"\bCCA\b|\bcomponent\s+criticality\s+(?:assessment|analysis)\b", re.I)),
    ("GMP protocol", re.compile(r"\bGMP\s+(?:protocol|validation|qualification)s?\b|\b(?:DQ|IQ|OQ)\s+protocols?\b", re.I)),
]


@dataclass
class RedditLead:
    uid: str
    subreddit: str
    title: str
    body: str
    url: str
    author: str
    created_utc: float
    matched_keywords: list[str]


def clean_text(raw: str) -> str:
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def match_target_keywords(title: str, body: str) -> list[str]:
    """Return list of matched GMP/reactor validation keywords."""
    combined = f"{title}\n{body}"
    matched: list[str] = []
    for label, pattern in KEYWORD_PATTERNS:
        if pattern.search(combined):
            matched.append(label)
    return matched


def _fetch_from_arctic_shift(subreddit: str, limit: int = 30, timeout: int = 15) -> list[dict[str, Any]]:
    resp = requests.get(
        ARCTIC_SHIFT_URL,
        params={"subreddit": subreddit, "sort": "desc", "limit": limit},
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        timeout=timeout,
    )
    if resp.status_code == 422:
        # Gentle retry once if Arctic Shift asks to slow down
        time.sleep(2.0)
        resp = requests.get(
            ARCTIC_SHIFT_URL,
            params={"subreddit": subreddit, "sort": "desc", "limit": limit},
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            timeout=timeout,
        )
    resp.raise_for_status()
    data = resp.json().get("data")
    return data if isinstance(data, list) else []


def _fetch_from_pullpush(subreddit: str, limit: int = 30, timeout: int = 20) -> list[dict[str, Any]]:
    resp = requests.get(
        PULLPUSH_URL,
        params={"subreddit": subreddit, "size": limit, "sort": "desc", "sort_type": "created_utc"},
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        timeout=timeout,
    )
    resp.raise_for_status()
    data = resp.json().get("data")
    return data if isinstance(data, list) else []


def _fetch_from_reddit_direct(subreddit: str, limit: int = 25, timeout: int = 12) -> list[dict[str, Any]]:
    """Fallback to direct Reddit JSON or Atom RSS feed."""
    headers = {"User-Agent": USER_AGENT}
    try:
        r_json = requests.get(
            REDDIT_JSON_TEMPLATE.format(subreddit=subreddit),
            params={"limit": limit},
            headers=headers,
            timeout=timeout,
        )
        if r_json.status_code == 200:
            children = (r_json.json().get("data") or {}).get("children") or []
            return [c.get("data") for c in children if isinstance(c, dict) and isinstance(c.get("data"), dict)]
    except Exception:
        pass

    r_rss = requests.get(
        REDDIT_RSS_TEMPLATE.format(subreddit=subreddit),
        headers=headers,
        timeout=timeout,
    )
    r_rss.raise_for_status()
    root = ET.fromstring(r_rss.text)
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    posts: list[dict[str, Any]] = []
    for entry in root.findall("atom:entry", ns):
        pid = (entry.findtext("atom:id", default="", namespaces=ns) or "").strip()
        title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
        content = (entry.findtext("atom:content", default="", namespaces=ns) or "").strip()
        link_el = entry.find("atom:link", ns)
        href = link_el.attrib.get("href", "") if link_el is not None else ""
        author_el = entry.find("atom:author/atom:name", ns)
        author = (author_el.text or "").lstrip("/u/") if author_el is not None else "reddit_user"
        if pid or href:
            posts.append(
                {
                    "id": pid.split("_")[-1] if "_" in pid else (pid or href),
                    "subreddit": subreddit,
                    "title": title,
                    "selftext": clean_text(content),
                    "url": href,
                    "author": author,
                    "created_utc": time.time(),
                }
            )
    return posts


def fetch_subreddit_posts(subreddit: str, limit: int = 30) -> list[dict[str, Any]]:
    """Resilient 3-tier Reddit fetcher (Arctic Shift JSON -> PullPush JSON -> Direct Reddit JSON/RSS)."""
    for fetcher_name, fn in (
        ("ArcticShift", _fetch_from_arctic_shift),
        ("PullPush", _fetch_from_pullpush),
        ("RedditDirect", _fetch_from_reddit_direct),
    ):
        try:
            items = fn(subreddit, limit=limit)
            if items:
                return items
        except Exception as exc:
            print(f"[WARN] r/{subreddit} ({fetcher_name}) 讀取失敗：{exc}", file=sys.stderr)
            continue
    return []


def collect_matching_leads(subreddits: list[str], per_sub_limit: int = 35) -> tuple[list[RedditLead], int]:
    """Scan target subreddits and filter posts matching GMP/reactor validation keywords."""
    leads: list[RedditLead] = []
    total_scanned = 0
    seen_local: set[str] = set()

    for idx, sub in enumerate(subreddits):
        if idx > 0:
            time.sleep(1.0)
        raw_posts = fetch_subreddit_posts(sub, limit=per_sub_limit)
        total_scanned += len(raw_posts)

        for post in raw_posts:
            if not isinstance(post, dict):
                continue
            post_id = str(post.get("id") or "").strip()
            if not post_id:
                continue
            uid = f"reddit:{post_id}"
            if uid in seen_local:
                continue
            seen_local.add(uid)

            title = clean_text(str(post.get("title") or ""))
            body = clean_text(str(post.get("selftext") or ""))
            if body in {"[removed]", "[deleted]"}:
                body = ""

            matched = match_target_keywords(title, body)
            if not matched:
                continue

            permalink = str(post.get("permalink") or "").strip()
            if permalink.startswith("/"):
                url = f"https://www.reddit.com{permalink}"
            elif post.get("full_link"):
                url = str(post["full_link"])
            elif str(post.get("url") or "").startswith("http"):
                url = str(post["url"])
            else:
                url = f"https://www.reddit.com/r/{sub}/comments/{post_id}/"

            leads.append(
                RedditLead(
                    uid=uid,
                    subreddit=str(post.get("subreddit") or sub),
                    title=title,
                    body=body,
                    url=url,
                    author=str(post.get("author") or "unknown"),
                    created_utc=float(post.get("created_utc") or time.time()),
                    matched_keywords=matched,
                )
            )

    leads.sort(key=lambda x: x.created_utc, reverse=True)
    return leads, total_scanned


def draft_engineer_reply(lead: RedditLead, gemini_api_key: str, calculator_url: str) -> str:
    """Generate a pure-value, non-promotional English reply in the voice of a 7-yr API engineer."""
    fallback_reply = (
        "From 7 years on the API synthesis & C&Q side: start by locking your system boundary on the P&IDs "
        "(vessel, overhead condenser, TCU thermal loop, and PLC/SCADA I/O) before writing a single IQ/OQ test. "
        "Run a quick 7-question ISPE Vol. 5 System Impact Assessment (SIA) to document why the boundary is "
        "Direct Impact, then separate Critical GMP instruments (CPP RTDs, ΔT thermal-shock clamps, agitation speed, "
        "21 CFR Part 11 audit trails) from GEP balance-of-plant items via a Component Criticality Assessment (CCA) "
        "so QA doesn't make you OQ every non-critical hand valve.\n\n"
        f"If you want a quick sanity check on the SIA classification and (A+B)x(C+D) qualification depth score, "
        f"here's a free browser calculator we use (no login/paywall): {calculator_url}"
    )

    key = (gemini_api_key or "").strip()
    if not key:
        return fallback_reply

    prompt = f"""You are a senior Chemical & Validation Engineer with 7 years of hands-on floor experience in API (Active Pharmaceutical Ingredient) manufacturing, commissioning & qualification (C&Q), glass-lined reactors, PLC/SCADA loops, ICH Q7, ISPE Baseline Guide Vol. 5, GAMP 5, and FDA 21 CFR Part 11.

Write a helpful, peer-to-peer Reddit comment replying to the post below:
- Subreddit: r/{lead.subreddit}
- Post Title: {lead.title}
- Post Content: {lead.body[:1800] or "(Title-only question)"}
- Matched Topics: {", ".join(lead.matched_keywords)}

STRICT WRITING RULES:
1. Pure engineering substance first (2 concise paragraphs, 90-130 words total, strictly under 850 characters total). Give specific, actionable floor-tested advice directly answering their question (e.g., P&ID boundary definition, ISPE 7-question SIA, separating Critical vs GEP instruments via CCA, `(A+B)x(C+D)` risk scoring, thermal shock `|IT-OT| <= 80°C` interlocks, or Part 11 audit trail checks—pick ONLY what actually fits their post).
2. Sound like a real, grounded plant engineer helping a colleague. ZERO marketing buzzwords, ZERO emojis, NEVER mention any paid product or Gumroad.
3. End naturally with one casual 1-sentence P.S. sharing this free browser-based ISPE SIA & Risk Score Calculator URL ({calculator_url}) in case it saves them spreadsheet setup time.
"""

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=30_000))
        for model_name in ("gemini-3.5-flash-lite", "gemini-3.8-flash"):
            try:
                resp = client.models.generate_content(model=model_name, contents=prompt)
                text = (resp.text or "").strip()
                if text:
                    text = text[:1600].strip()
                    if calculator_url.rstrip("/") not in text:
                        text = f"{text}\n\nP.S. Free interactive ISPE SIA & risk score calculator if useful: {calculator_url}"
                    return text
            except Exception:
                continue
    except Exception as exc:
        print(f"[WARN] Gemini 回覆草稿生成失敗，改用工程師預設模板（{exc}）", file=sys.stderr)

    return fallback_reply


def load_seen_ids(path: Path = SEEN_LEADS_PATH) -> list[str]:
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8-sig") as f:
            data = json.load(f)
        if isinstance(data, list):
            return [str(x) for x in data]
    except Exception as exc:
        print(f"[WARN] 讀取 seen_pharma_leads.json 失敗：{exc}", file=sys.stderr)
    return []


def save_seen_ids(seen_ids: list[str], path: Path = SEEN_LEADS_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(seen_ids, f, ensure_ascii=False, indent=2)
        f.write("\n")


def build_lead_embed(lead: RedditLead, reply_draft: str) -> dict[str, Any]:
    posted_tw = datetime.fromtimestamp(lead.created_utc, tz=TAIPEI_TZ).strftime("%Y-%m-%d %H:%M")
    snippet = lead.body[:280] + ("..." if len(lead.body) > 280 else "")
    if not snippet:
        snippet = "（無內文，僅標題提問）"

    fields = [
        {"name": "🧪 看板 / 作者", "value": f"`r/{lead.subreddit}` • u/{lead.author}", "inline": True},
        {"name": "🎯 命中關鍵字", "value": ", ".join(f"`{k}`" for k in lead.matched_keywords), "inline": True},
        {"name": "🕒 發文時間", "value": f"{posted_tw} (台灣時間)", "inline": True},
        {"name": "💬 原文摘要", "value": snippet, "inline": False},
    ]

    if len(reply_draft) <= 980:
        fields.append(
            {
                "name": "✍️ 7 年 API 工程師乾貨回覆草稿（可直接複製貼上）",
                "value": f"```text\n{reply_draft}\n```",
                "inline": False,
            }
        )
    else:
        part1 = reply_draft[:950]
        part2 = reply_draft[950:1900]
        fields.append(
            {
                "name": "✍️ 7 年 API 工程師乾貨回覆草稿（1/2）",
                "value": f"```text\n{part1}\n```",
                "inline": False,
            }
        )
        fields.append(
            {
                "name": "✍️ 7 年 API 工程師乾貨回覆草稿（2/2）",
                "value": f"```text\n{part2}\n```",
                "inline": False,
            }
        )

    fields.append({"name": "🔗 原帖直達", "value": f"[前往 Reddit 貼文回覆]({lead.url})", "inline": False})

    now_tw = datetime.now(TAIPEI_TZ).strftime("%Y-%m-%d %H:%M")
    return {
        "embeds": [
            {
                "title": f"🎯 藥廠高意向潛客｜{lead.title[:220]}",
                "url": lead.url,
                "color": 0x0EA5E9,
                "fields": fields,
                "footer": {"text": f"歐美藥廠買家雷達 • {now_tw} (台灣時間)"},
            }
        ]
    }


def resolve_discord_webhook() -> str:
    """Resolve DISCORD_WEBHOOK_URL with graceful fallback to existing configured webhooks."""
    for env_name in ("DISCORD_WEBHOOK_URL", "DISCORD_BOUNTY_WEBHOOK", "DISCORD_REPORT_WEBHOOK"):
        val = os.getenv(env_name, "").strip()
        if val and not val.endswith("your-bounty-webhook-token") and not val.endswith("your-report-webhook-token"):
            return val
    return ""


def main() -> int:
    parser = argparse.ArgumentParser(description="歐美藥廠買家雷達（Reddit GMP / IQ OQ 潛客巡邏）")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="僅掃描並預覽命中貼文與 AI 回覆草稿，不發送 Discord 也不更新 seen_pharma_leads.json",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="單次最多推播筆數（預設 5 筆）",
    )
    parser.add_argument(
        "--per-sub",
        type=int,
        default=35,
        help="每個看板抓取最新貼文數（預設 35 篇）",
    )
    args = parser.parse_args()

    load_dotenv(PROJECT_ROOT / ".env")

    webhook_url = resolve_discord_webhook()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    calculator_url = os.getenv("CALCULATOR_URL", DEFAULT_CALCULATOR_URL).strip() or DEFAULT_CALCULATOR_URL

    seen_list = load_seen_ids()
    seen_set = set(seen_list)

    leads, total_scanned = collect_matching_leads(TARGET_SUBREDDITS, per_sub_limit=args.per_sub)
    print(
        f"[INFO] 已掃描 {len(TARGET_SUBREDDITS)} 個歐美藥廠/化工看板共 {total_scanned} 篇最新貼文，"
        f"命中關鍵字 {len(leads)} 篇。"
    )

    new_leads = [item for item in leads if item.uid not in seen_set]
    if not new_leads:
        print("[INFO] 本次無全新高意向求助帖，靜默結束。")
        return 0

    to_process = new_leads[: max(1, args.limit)]

    if args.dry_run:
        print(f"[DRY-RUN] 發現 {len(new_leads)} 篇新潛客貼文，預覽前 {len(to_process)} 篇：")
        for item in to_process:
            draft = draft_engineer_reply(item, gemini_api_key=gemini_key, calculator_url=calculator_url)
            print("-" * 68)
            print(f"UID     : {item.uid} | r/{item.subreddit} | Keywords: {item.matched_keywords}")
            print(f"Title   : {item.title}")
            print(f"URL     : {item.url}")
            print(f"Draft   :\n{draft}\n")
        return 0

    if not webhook_url:
        print("[ERROR] 未設定 DISCORD_WEBHOOK_URL（或備援 Webhook）。", file=sys.stderr)
        return 1

    sent_count = 0
    for item in to_process:
        draft = draft_engineer_reply(item, gemini_api_key=gemini_key, calculator_url=calculator_url)
        payload = build_lead_embed(item, draft)
        try:
            resp = requests.post(webhook_url, json=payload, timeout=15)
            resp.raise_for_status()
            seen_list.append(item.uid)
            seen_set.add(item.uid)
            sent_count += 1
            time.sleep(0.7)
        except Exception as exc:
            print(f"[ERROR] 推播 {item.uid} 失敗：{exc}", file=sys.stderr)

    if sent_count > 0:
        save_seen_ids(seen_list)
        print(f"[OK] 成功推播 {sent_count} 篇藥廠潛客貼文並更新 data/seen_pharma_leads.json。")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
