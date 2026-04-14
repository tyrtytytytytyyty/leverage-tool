"""
Collects trending topics from multiple free sources:
- Google Trends (pytrends)
- YouTube trending (RSS)
- TikTok Discover (Playwright)

Returns a flat list of trend strings for the idea generator to use.
"""
import asyncio
import httpx
import logging
import xml.etree.ElementTree as ET
from playwright.async_api import async_playwright

logger = logging.getLogger(__name__)


async def get_google_trends(niche: str = None) -> list[str]:
    """Pull daily trending searches from Google Trends via pytrends."""
    try:
        # Run pytrends in executor since it's sync
        loop = asyncio.get_event_loop()
        trends = await loop.run_in_executor(None, _fetch_google_trends, niche)
        logger.info(f"Google Trends: {len(trends)} results")
        return trends
    except Exception as e:
        logger.warning(f"Google Trends failed: {e}")
        return []


def _fetch_google_trends(niche: str = None) -> list[str]:
    try:
        from pytrends.request import TrendReq
        pt = TrendReq(hl="en-US", tz=360)

        if niche:
            pt.build_payload([niche], timeframe="now 7-d")
            related = pt.related_queries()
            items = []
            for kw, data in related.items():
                if data and data.get("rising") is not None:
                    df = data["rising"]
                    if df is not None and not df.empty:
                        items.extend(df["query"].tolist()[:10])
            if not items:
                # Fall back to trending searches
                trending = pt.trending_searches(pn="united_states")
                items = trending[0].tolist()[:20]
            return items
        else:
            trending = pt.trending_searches(pn="united_states")
            return trending[0].tolist()[:20]
    except Exception as e:
        logger.warning(f"pytrends inner error: {e}")
        return []


async def get_youtube_trending() -> list[str]:
    """Pull YouTube trending titles via their public RSS feed."""
    url = "https://www.youtube.com/feeds/videos.xml?chart=mostpopular&regionCode=US"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(url, headers={"User-Agent": "Mozilla/5.0"})
            response.raise_for_status()
            root = ET.fromstring(response.text)
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            titles = []
            for entry in root.findall("atom:entry", ns)[:15]:
                title_el = entry.find("atom:title", ns)
                if title_el is not None and title_el.text:
                    titles.append(title_el.text.strip())
            logger.info(f"YouTube Trending: {len(titles)} titles")
            return titles
    except Exception as e:
        logger.warning(f"YouTube trending failed: {e}")
        return []


async def get_tiktok_trends() -> list[str]:
    """Scrape TikTok's discover/explore page for trending hashtags."""
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            )
            page = await context.new_page()

            await page.goto("https://www.tiktok.com/explore", timeout=20000)
            await page.wait_for_timeout(3000)

            # Extract hashtag/trend text
            texts = await page.evaluate("""
                () => {
                    const els = document.querySelectorAll('[data-e2e="explore-item"] span, .tiktok-trending span');
                    return Array.from(els).map(el => el.textContent.trim()).filter(t => t.length > 2);
                }
            """)

            await browser.close()
            trends = list(set(t for t in texts if t and not t.startswith("#")))[:15]
            logger.info(f"TikTok Trends: {len(trends)} results")
            return trends
    except Exception as e:
        logger.warning(f"TikTok scrape failed (non-critical): {e}")
        return []


async def collect_all_trends(niche: str = None) -> list[str]:
    """
    Gather trends from all sources in parallel and deduplicate.
    niche: if set, bias Google Trends toward that topic.
    """
    google, youtube, tiktok = await asyncio.gather(
        get_google_trends(niche),
        get_youtube_trending(),
        get_tiktok_trends(),
        return_exceptions=True,
    )

    all_trends = []
    for source in [google, youtube, tiktok]:
        if isinstance(source, list):
            all_trends.extend(source)

    # Deduplicate while preserving order
    seen = set()
    unique = []
    for t in all_trends:
        key = t.lower().strip()
        if key not in seen:
            seen.add(key)
            unique.append(t)

    logger.info(f"Total unique trends collected: {len(unique)}")
    return unique[:30]
