"""
Discovers new Instagram creator candidates via DuckDuckGo web search.
Searches for creators matching the ICP niche and saves them as candidate files.
Does NOT scrape Instagram directly — uses public search results only.
"""
import asyncio
import json
import re
import logging
from pathlib import Path

import httpx
from duckduckgo_search import DDGS

from workers.instagram.icp import ICP, load_seeds, load_candidates

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).parent.parent.parent
CANDIDATES_DIR = BASE_DIR / "data" / "instagram_candidates"

# Search queries designed to surface niche Instagram creators
SEARCH_QUERIES = [
    'site:instagram.com "looksmaxxing" OR "looksmax" "coaching" OR "skool" OR "1:1"',
    'site:instagram.com "male self improvement" "coaching" OR "mentorship" OR "whop"',
    'site:instagram.com "transformation" "self improvement" "coaching" OR "skool" OR "discord"',
    'site:instagram.com "glow up" "confidence" "coaching" OR "1:1" OR "mentorship"',
    'site:instagram.com "dating advice" "self improvement" coaching OR skool OR mentorship',
    '"instagram.com" looksmaxxing "self improvement" coaching OR "skool community" OR whop',
    '"instagram.com" "male self improvement" "skool" OR "whop" OR "discord" coaching',
]

INSTAGRAM_URL_PATTERN = re.compile(r'instagram\.com/([A-Za-z0-9._]{2,30})/?')
SKIP_PATHS = {
    "p", "reel", "reels", "stories", "explore", "accounts",
    "tv", "ar", "about", "blog", "press", "api", "legal",
    "privacy", "terms", "help", "support", "directory",
}

FOLLOWER_PATTERNS = [
    re.compile(r'([\d,.]+[kKmM]?)\s*(?:followers|Followers)'),
    re.compile(r'(\d[\d,]*)\s*(?:k|K)\s*(?:followers|Followers)'),
]


def _parse_followers(text: str) -> int:
    """Try to extract a follower count from a snippet of text."""
    for pattern in FOLLOWER_PATTERNS:
        match = pattern.search(text)
        if match:
            raw = match.group(1).replace(",", "").lower()
            try:
                if raw.endswith("m"):
                    return int(float(raw[:-1]) * 1_000_000)
                elif raw.endswith("k"):
                    return int(float(raw[:-1]) * 1_000)
                else:
                    return int(raw)
            except ValueError:
                pass
    return 0


def _extract_usernames_from_html(html: str) -> list[str]:
    """Pull Instagram usernames out of raw HTML/search results."""
    matches = INSTAGRAM_URL_PATTERN.findall(html)
    seen, result = set(), []
    for m in matches:
        username = m.strip().lower().rstrip("/")
        if username in SKIP_PATHS or username in seen:
            continue
        seen.add(username)
        result.append(username)
    return result


def _ddg_search(query: str) -> list[dict]:
    """Run a DuckDuckGo text search and return results."""
    try:
        with DDGS() as ddgs:
            return list(ddgs.text(query, max_results=15))
    except Exception as e:
        logger.warning(f"DDG search failed: {e}")
        return []


async def discover_creators(max_new: int = 15) -> list[str]:
    """
    Run all search queries, extract usernames, skip already known ones.
    Returns list of new usernames discovered.
    """
    CANDIDATES_DIR.mkdir(parents=True, exist_ok=True)

    seeds = {s.lower() for s in load_seeds()}
    existing = {c.get("username", "").lower() for c in load_candidates()}
    known = seeds | existing

    found_with_snippets: dict[str, str] = {}

    loop = asyncio.get_event_loop()

    for query in SEARCH_QUERIES:
        results = await loop.run_in_executor(None, _ddg_search, query)
        for r in results:
            combined = f"{r.get('title','')} {r.get('body','')} {r.get('href','')}"
            usernames = _extract_usernames_from_html(combined)
            for u in usernames:
                if u not in known and u not in found_with_snippets:
                    found_with_snippets[u] = combined  # save snippet for enrichment
        # Small delay to be polite to DDG
        await asyncio.sleep(1.5)

    new_usernames = list(found_with_snippets.keys())[:max_new]
    logger.info(f"Discovered {len(new_usernames)} new creator candidates")

    # Save as candidate files
    for username in new_usernames:
        snippet = found_with_snippets.get(username, "")
        followers = _parse_followers(snippet)
        candidate = {
            "username": username,
            "followers": followers,
            "bio": "",
            "offer": "",
            "content_style": [],
            "posting_frequency": "unknown",
            "notes": ["discovered via web search", "needs manual review or enrichment"],
            "snippet": snippet[:300],
        }
        out_path = CANDIDATES_DIR / f"{username}.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(candidate, f, indent=2)

    return new_usernames


async def load_all_candidates_for_scoring() -> list[dict]:
    """
    Load every candidate file (seeds + discovered) and return as list.
    """
    CANDIDATES_DIR.mkdir(parents=True, exist_ok=True)
    candidates = []
    for f in CANDIDATES_DIR.glob("*.json"):
        try:
            with open(f, encoding="utf-8") as fp:
                data = json.load(fp)
                if "username" in data:
                    candidates.append(data)
        except Exception:
            pass
    logger.info(f"Loaded {len(candidates)} candidates for scoring")
    return candidates
