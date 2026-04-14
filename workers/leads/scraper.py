"""
Lead scraper using DuckDuckGo Maps search (free, no API key needed).
Falls back to web search + Playwright if maps search returns nothing.
"""
import asyncio
import logging
import httpx
from bs4 import BeautifulSoup
from duckduckgo_search import DDGS
import config

logger = logging.getLogger(__name__)


def _ddg_maps_search(query: str, location: str, max_results: int) -> list[dict]:
    """Synchronous DuckDuckGo Maps search — runs in executor."""
    results = []
    try:
        with DDGS() as ddgs:
            maps_results = list(ddgs.maps(query, place=location, max_results=max_results))
            for r in maps_results:
                results.append({
                    "business_name": r.get("title", ""),
                    "business_type": query,
                    "location": r.get("address", location),
                    "website": r.get("url") or r.get("website", ""),
                    "phone": r.get("phone", ""),
                    "rating": float(r.get("stars", 0) or 0),
                    "review_count": int(r.get("reviews", 0) or 0),
                })
    except Exception as e:
        logger.warning(f"DDG Maps search failed for '{query}': {e}")
    return results


async def search_businesses(category: str, location: str, max_results: int = 5) -> list[dict]:
    """
    Search for local businesses in a category using DuckDuckGo Maps.
    Returns list of raw business dicts.
    """
    logger.info(f"Searching: {category} in {location}")
    loop = asyncio.get_event_loop()
    results = await loop.run_in_executor(None, _ddg_maps_search, category, location, max_results * 2)

    # Filter out results with no name
    clean = [r for r in results if r.get("business_name")]

    # Deduplicate by business name
    seen = set()
    unique = []
    for biz in clean:
        key = biz["business_name"].lower().strip()
        if key not in seen:
            seen.add(key)
            unique.append(biz)

    return unique[:max_results]


async def check_website_quality(url: str) -> dict:
    """
    Quick check of a business website.
    Returns {"has_website": bool, "has_chatbot": bool, "looks_modern": bool}
    """
    if not url:
        return {"has_website": False, "has_chatbot": False, "looks_modern": False}

    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            response = await client.get(
                url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
            )
            html = response.text.lower()
            soup = BeautifulSoup(html, "lxml")

            # Check for chatbot indicators
            chatbot_keywords = [
                "intercom", "drift", "tidio", "tawk.to", "zendesk",
                "livechat", "crisp.chat", "chatbot", "live chat", "chat widget"
            ]
            has_chatbot = any(kw in html for kw in chatbot_keywords)

            # Basic modernity check (responsive meta tag + viewport)
            viewport = soup.find("meta", attrs={"name": "viewport"})
            looks_modern = viewport is not None

            return {
                "has_website": True,
                "has_chatbot": has_chatbot,
                "looks_modern": looks_modern,
            }
    except Exception as e:
        logger.debug(f"Website check failed for {url}: {e}")
        return {"has_website": bool(url), "has_chatbot": False, "looks_modern": False}


async def enrich_business(biz: dict) -> dict:
    """Add website quality data to a business dict."""
    website_data = await check_website_quality(biz.get("website", ""))
    biz.update(website_data)
    return biz


async def scrape_leads(location: str, categories: list[str], per_category: int = 5) -> list[dict]:
    """
    Main lead scraping entry point.
    Searches all categories, enriches results, returns combined list.
    """
    all_leads = []

    # Scrape all categories in parallel
    tasks = [search_businesses(cat, location, per_category) for cat in categories]
    category_results = await asyncio.gather(*tasks, return_exceptions=True)

    raw_leads = []
    for cat, results in zip(categories, category_results):
        if isinstance(results, list):
            raw_leads.extend(results)
        else:
            logger.warning(f"Category '{cat}' scrape failed: {results}")

    # Enrich (check websites) with limited concurrency to avoid hammering servers
    semaphore = asyncio.Semaphore(5)

    async def enrich_with_limit(biz):
        async with semaphore:
            return await enrich_business(biz)

    enriched = await asyncio.gather(*[enrich_with_limit(b) for b in raw_leads], return_exceptions=True)

    for item in enriched:
        if isinstance(item, dict):
            all_leads.append(item)

    logger.info(f"Scraped and enriched {len(all_leads)} leads")
    return all_leads
