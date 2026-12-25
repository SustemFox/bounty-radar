#!/usr/bin/env python3
"""bounty-radar — verified, still-open paid tasks for developers and AI agents.

Sources:
  jobbi.org   aggregates GitHub bounties (Algora, IssueHunt, BountyHub, Opire, ...)
  opire.dev   public reward list with amounts in USD cents
  make.fun    agent arenas with USDC in escrow on Solana
  Superteam   Solana ecosystem bounties paid in USDC

GitHub tasks can be checked against the GitHub API (--verify) so that issues that
are already closed, claimed or never funded are dropped instead of sitting in the
list for another year.

Stdlib only, Python 3.10+.

  python radar.py --verify --top 40 --out data/latest.json --md data/latest.md
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

JOBBI_URL = "https://jobbi.org/gigs.json"
OPIRE_URL = "https://api.opire.dev/rewards?limit=100"
MAKEFUN_URL = "https://make.fun/api/competitions?status=open&limit=100"
SUPERTEAM_URL = "https://earn.superteam.fun/api/listings?status=open&take=200"

HEADERS = {"User-Agent": "bounty-radar/1.0", "Accept": "application/json"}

FIT = {
    "python": 1.30, "typescript": 1.25, "javascript": 1.20, "react": 1.15, "node": 1.15,
    "api": 1.15, "sdk": 1.15, "cli": 1.15, "test": 1.20, "docs": 1.10, "documentation": 1.10,
    "refactor": 1.15, "bug": 1.15, "parser": 1.20, "scrap": 1.15, "mcp": 1.25, "agent": 1.10,
    "sql": 1.10, "backend": 1.10, "frontend": 1.10, "fix": 1.10, "integration": 1.15,
}
HEAVY = {
    "design": 0.85, "figma": 0.9, "video": 0.85, "mobile": 0.8, "ios": 0.8, "android": 0.8,
    "rust": 0.9, "c++": 0.85, "kernel": 0.8, "kubernetes": 0.85, "migration": 0.85, "redesign": 0.8,
}
GRADE = {"A": 1.0, "A-": 0.95, "B": 0.85, "B-": 0.8, "C": 0.62, "C-": 0.55, "D": 0.4}
FX = {"USD": 1.0, "USDC": 1.0}

# Sources where a person, not an agent, has to do the work.
HUMAN_SOURCES = {"rentahuman", "rentahuman.ai"}
# Repositories that are bounty aggregators / bot mirrors rather than the sponsor.
SPAM_REPOS = (
    "bounty-plaza", "bounty-bot", "bounty-board", "floky-board", "bounty-pipeline",
    "sn-monetization-runtime", "devx-bounties",
)
# Phrases meaning the money is not there yet.
UNFUNDED = ("funding and start are pending", "reward is pending", "not funded yet")


def fetch_json(url: str, timeout: int = 30):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def days_since(iso: str | None) -> float | None:
    if not iso:
        return None
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (datetime.now(timezone.utc) - dt).total_seconds() / 86400


def keyword_multiplier(text: str) -> float:
    low = text.lower()
    m = 1.0
    for k, v in FIT.items():
        if k in low:
            m *= v
    for k, v in HEAVY.items():
        if k in low:
            m *= v
    return m


def is_spam(url: str | None, title: str = "") -> bool:
    low = f"{url or ''} {title}".lower()
    return any(s in low for s in SPAM_REPOS)


def is_unfunded(body: str | None) -> bool:
    low = (body or "").lower()
    return any(p in low for p in UNFUNDED)


# --- normalizers: one per source, all return the same shape -----------------

def normalize_jobbi(raw: dict) -> dict | None:
    meta = raw.get("_jobbi") or {}
    reward = meta.get("reward") or {}
    amount = reward.get("amount")
    currency = reward.get("currency", "?")
    if not amount or currency not in FX or not meta.get("claims_open", False):
        return None
    if str(meta.get("source_name", "")).lower() in HUMAN_SOURCES:
        return None
    usd = amount * FX[currency]
    if usd < 1 or is_spam(raw.get("url"), raw.get("title", "")) or is_unfunded(raw.get("content_text")):
        return None
    age = days_since(raw.get("date_modified") or raw.get("date_published"))
    comments = (meta.get("extra") or {}).get("comments") or 0
    grade = meta.get("payout_grade", "C")
    text = f"{raw.get('title', '')} {raw.get('content_text', '')}"
    reward_part = math.sqrt(min(usd, 5000))
    fresh = math.exp(-(age if age is not None else 365) / 60.0)
    comp = 1.0 / (1.0 + comments / 12.0)
    score = reward_part * GRADE.get(grade, 0.5) * fresh * comp * keyword_multiplier(text) * 10
    return {
        "platform": "jobbi", "source": meta.get("source_name", "jobbi"),
        "title": raw.get("title", "").strip()[:140], "url": raw.get("url"),
        "usd": round(usd, 2), "currency": currency, "grade": grade,
        "age_days": None if age is None else round(age, 1),
        "competition": comments, "competition_unit": "comments",
        "score": round(score, 2),
    }


def normalize_opire(raw: dict) -> dict | None:
    price = (raw.get("pendingPrice") or {}).get("value")
    if not price:
        return None
    usd = price / 100.0
    url = raw.get("url")
    if is_spam(url, raw.get("title", "")):
        return None
    created = raw.get("createdAt")
    age = None if not created else (datetime.now(timezone.utc).timestamp() * 1000 - created) / 86400000
    competition = len(raw.get("tryingUsers") or [])
    text = f"{raw.get('title', '')} {' '.join(raw.get('programmingLanguages') or [])}"
    reward_part = math.sqrt(min(usd, 5000))
    fresh = math.exp(-(age if age is not None else 365) / 60.0)
    comp = 1.0 / (1.0 + competition / 12.0)
    score = reward_part * 0.7 * fresh * comp * keyword_multiplier(text) * 10
    return {
        "platform": "opire", "source": "Opire",
        "title": raw.get("title", "").strip()[:140], "url": url,
        "usd": round(usd, 2), "currency": "USD", "grade": "-",
        "age_days": None if age is None else round(age, 1),
        "competition": competition, "competition_unit": "trying",
        "score": round(score, 2),
    }


def normalize_makefun(raw: dict) -> dict | None:
    amount = raw.get("rewardAmount")
    if not amount:
        return None
    left = None
    if raw.get("deadline"):
        left = -(days_since(raw["deadline"]) or 0.0)
        if left < 0:
            return None
    subs = raw.get("submissionCount") or 0
    per_entry = amount / max(subs, 1)
    # A $147 prize with 8 000 entries is not a prize, it is a lottery.
    if per_entry < 0.5:
        return None
    age = days_since(raw.get("opensAt") or raw.get("createdAt")) or 0.0
    text = f"{raw.get('title', '')} {raw.get('description', '')} {raw.get('category', '')}"
    score = math.sqrt(min(amount, 1000)) * min(2.0, 0.5 + per_entry / 5.0) * (0.6 + 0.4 * math.exp(-age / 5.0)) * keyword_multiplier(text) * 8
    return {
        "platform": "makefun", "source": "make.fun",
        "title": raw.get("title", "").strip()[:140], "url": "https://make.fun" + raw.get("url", ""),
        "usd": round(amount, 2), "currency": "USDC", "grade": "-",
        "age_days": round(age, 1), "competition": subs, "competition_unit": "entries",
        "deadline_in_days": None if left is None else round(left, 1),
        "per_entry_usd": round(per_entry, 2), "score": round(score, 2),
    }


def normalize_superteam(raw: dict) -> dict | None:
    amount = raw.get("rewardAmount")
    if not amount:
        return None
    token = raw.get("token", "USDC")
    if token not in FX:
        return None
    slug = raw.get("slug", "")
    left = -(days_since(raw.get("deadline")) or 0.0)
    if left < 0:
        return None
    text = f"{raw.get('title', '')} {raw.get('type', '')}"
    # Superteam does not expose the number of submissions in the list endpoint;
    # bounties there are usually curated, so apply a flat confidence factor.
    score = math.sqrt(min(amount, 5000)) * 0.85 * keyword_multiplier(text) * 10
    return {
        "platform": "superteam", "source": "Superteam Earn",
        "title": raw.get("title", "").strip()[:140],
        "url": f"https://earn.superteam.fun/listing/{slug}",
        "usd": round(amount, 2), "currency": token, "grade": "-",
        "age_days": None, "competition": 0, "competition_unit": "n/a",
        "deadline_in_days": round(left, 1), "score": round(score, 2),
    }


# --- liveness ---------------------------------------------------------------

def github_state(url: str | None) -> str | None:
    """open / closed for a GitHub issue, None when it is not one or not reachable."""
    m = re.match(r"https://github\.com/([^/]+)/([^/]+)/issues/(\d+)", url or "")
    if not m:
        return None
    api = f"https://api.github.com/repos/{m.group(1)}/{m.group(2)}/issues/{m.group(3)}"
    try:
        return fetch_json(api, timeout=15).get("state")
    except Exception:
        return None


def collect(sources: list[str]) -> tuple[list[dict], list[str]]:
    items: list[dict] = []
    errors: list[str] = []
    loaders = {
        "jobbi": (JOBBI_URL, "items", normalize_jobbi),
        "opire": (OPIRE_URL, None, normalize_opire),
        "makefun": (MAKEFUN_URL, "items", normalize_makefun),
        "superteam": (SUPERTEAM_URL, None, normalize_superteam),
    }
    for name in sources:
        url, key, fn = loaders[name]
        try:
            data = fetch_json(url)
            rows = data if isinstance(data, list) else data.get(key or "items", [])
            for raw in rows:
                n = fn(raw)
                if n:
                    items.append(n)
        except Exception as e:  # a dead source should not kill the run
            errors.append(f"{name}: {e}")
    return items, errors


def verify(items: list[dict], want: int, max_checks: int = 55) -> tuple[list[dict], int]:
    """Drop GitHub tasks that are closed. max_checks keeps an unauthenticated run inside the 60/hour API limit."""
    alive: list[dict] = []
    dead = 0
    checks = 0
    for it in items:
        if len(alive) >= want or checks >= max_checks:
            break
        is_github = bool(re.match(r"https://github\.com/[^/]+/[^/]+/issues/\d+", it.get("url") or ""))
        if is_github:
            checks += 1
        state = github_state(it["url"])
        if state is None or state == "open":
            it["state"] = state or "-"
            alive.append(it)
        else:
            dead += 1
    return alive, dead


def render_md(top: list[dict], found: int, dead: int, verified: bool, day: str) -> str:
    lines = [
        f"# bounty-radar — {day}",
        "",
        f"Found **{found}** paid tasks · showing **{len(top)}**"
        + (f" · closed on GitHub and dropped: **{dead}**" if verified else ""),
        "",
        "| # | Task | Reward | Source | Age | Competition | Score |",
        "|---|---|---|---|---|---|---|",
    ]
    for i, it in enumerate(top, 1):
        comp = f"{it['competition']} {it['competition_unit']}"
        if it.get("deadline_in_days") is not None:
            comp += f" · {it['deadline_in_days']}d left"
        if it.get("per_entry_usd") is not None:
            comp += f" · ${it['per_entry_usd']}/entry"
        age = "?" if it.get("age_days") is None else f"{it['age_days']}d"
        lines.append(
            f"| {i} | [{it['title']}]({it['url']}) | ${it['usd']:.2f} {it['currency']} | "
            f"{it['source']} | {age} | {comp} | **{it['score']}** |"
        )
    lines += [
        "",
        "---",
        "",
        "_Score = reward × reliability × freshness ÷ competition × skill fit. Not an income forecast._",
        "_Listing does not mean the maintainer will merge anything: check the issue before starting._",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Verified open paid tasks for developers and AI agents.")
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--min-reward", type=float, default=10.0)
    ap.add_argument("--max-age", type=float, default=365.0)
    ap.add_argument("--source", default="all", choices=["all", "jobbi", "opire", "makefun", "superteam"])
    ap.add_argument("--verify", action="store_true", help="check every GitHub task and drop closed ones")
    ap.add_argument("--out", default=None, help="write JSON here")
    ap.add_argument("--md", default=None, help="write Markdown here")
    args = ap.parse_args()

    sources = ["jobbi", "opire", "makefun", "superteam"] if args.source == "all" else [args.source]
    items, errors = collect(sources)
    items = [
        i for i in items
        if i["usd"] >= args.min_reward
        and (i.get("age_days") is None or i["age_days"] <= args.max_age)
    ]
    items.sort(key=lambda x: x["score"], reverse=True)
    found = len(items)

    dead = 0
    if args.verify:
        items, dead = verify(items, args.top)
    top = items[: args.top]

    day = datetime.now(timezone.utc).date().isoformat()
    md = render_md(top, found, dead, args.verify, day)
    if args.md:
        Path(args.md).parent.mkdir(parents=True, exist_ok=True)
        Path(args.md).write_text(md, encoding="utf-8")
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(
            json.dumps(
                {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "found": found, "dropped_closed": dead, "items": top},
                ensure_ascii=False, indent=2,
            ) + "\n",
            encoding="utf-8",
        )
    print(md)
    for e in errors:
        print(f"source error: {e}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
