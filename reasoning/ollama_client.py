"""
Thin async wrapper around the Ollama HTTP API.
Keeps all LLM calls in one place so the model can be swapped easily.
"""
import httpx
import json
import logging
import config

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(120.0)  # Local models can be slow


async def _post(endpoint: str, body: dict) -> dict:
    url = f"{config.OLLAMA_HOST}{endpoint}"
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        response = await client.post(url, json=body)
        response.raise_for_status()
        return response.json()


async def is_available() -> bool:
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(5.0)) as client:
            r = await client.get(f"{config.OLLAMA_HOST}/api/tags")
            return r.status_code == 200
    except Exception:
        return False


async def chat(messages: list[dict], system: str = None) -> str:
    """
    Send a chat request to Ollama.
    messages: [{"role": "user"/"assistant", "content": "..."}]
    Returns the assistant's reply as a string.
    """
    payload = {
        "model": config.OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
    }
    if system:
        payload["system"] = system

    try:
        result = await _post("/api/chat", payload)
        return result["message"]["content"].strip()
    except Exception as e:
        logger.error(f"Ollama chat error: {e}")
        raise


async def generate(prompt: str, system: str = None) -> str:
    """Simple single-prompt generation."""
    payload = {
        "model": config.OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
    }
    if system:
        payload["system"] = system

    try:
        result = await _post("/api/generate", payload)
        return result["response"].strip()
    except Exception as e:
        logger.error(f"Ollama generate error: {e}")
        raise


async def rank_ideas(ideas: list[str], niche: str) -> list[dict]:
    """
    Ask Ollama to rank a list of video ideas by viral potential.
    Returns list of {"idea": str, "score": int, "reason": str}
    """
    ideas_text = "\n".join(f"{i+1}. {idea}" for i, idea in enumerate(ideas))
    prompt = f"""You are a viral content strategist for short-form video (TikTok/Instagram Reels).

Niche: {niche}

Video ideas to rank:
{ideas_text}

For each idea, give a score from 1-10 based on:
- Viral potential (hook strength, shareability)
- Clarity and simplicity
- Fit for the niche
- Current trend alignment

Respond ONLY with valid JSON array, no markdown:
[{{"idea": "...", "score": 8, "reason": "..."}}]"""

    response = await generate(prompt)

    # Strip markdown code blocks if model wraps them
    clean = response.strip()
    if clean.startswith("```"):
        clean = clean.split("```")[1]
        if clean.startswith("json"):
            clean = clean[4:]
    clean = clean.strip()

    try:
        return json.loads(clean)
    except json.JSONDecodeError:
        logger.warning("Ollama returned non-JSON for ranking, returning raw")
        return [{"idea": idea, "score": 5, "reason": "Ranking unavailable"} for idea in ideas]


async def suggest_niches(trends: list[str]) -> list[dict]:
    """
    Given trending topics, suggest 5 content niches for AI video creation.
    Returns list of {"niche": str, "why": str}
    """
    trends_text = ", ".join(trends[:20])
    prompt = f"""You are a content strategist specializing in AI-generated video content.

Current trending topics: {trends_text}

Suggest exactly 5 specific content niches that:
1. Have consistent audience demand
2. Can be made primarily with AI tools (no face needed)
3. Are monetizable via views/sponsorships
4. Work well on TikTok and Instagram Reels

Respond ONLY with valid JSON array, no markdown:
[{{"niche": "...", "why": "..."}}]"""

    response = await generate(prompt)
    clean = response.strip()
    if clean.startswith("```"):
        clean = clean.split("```")[1]
        if clean.startswith("json"):
            clean = clean[4:]
    clean = clean.strip()

    try:
        return json.loads(clean)
    except json.JSONDecodeError:
        return [
            {"niche": "AI productivity tips", "why": "High demand, easy to produce"},
            {"niche": "Money-saving life hacks", "why": "Evergreen viral content"},
            {"niche": "Crazy facts & history", "why": "Faceless, scriptable, broad appeal"},
            {"niche": "Tech news explained simply", "why": "Growing AI interest"},
            {"niche": "Business ideas & side hustles", "why": "High engagement niche"},
        ]


async def generate_video_ideas(niche: str, trends: list[str], count: int = 5) -> list[dict]:
    """
    Generate video ideas for a specific niche based on current trends.
    Returns list of {"title": str, "hook": str, "format": str, "script_outline": str}
    """
    trends_text = ", ".join(trends[:15]) if trends else "general content"
    prompt = f"""You are a viral short-form video scriptwriter.

Content niche: {niche}
Current trends to draw from: {trends_text}

Generate exactly {count} unique video ideas for TikTok/Instagram Reels.

Each idea must have a scroll-stopping hook (first line that makes people watch).

Respond ONLY with valid JSON array, no markdown:
[
  {{
    "title": "Short video title",
    "hook": "The first spoken or on-screen line (must be compelling)",
    "format": "One of: talking head, text-on-screen, listicle, story, comparison, reaction",
    "script_outline": "3-5 sentence outline of the full video flow"
  }}
]"""

    response = await generate(prompt)
    clean = response.strip()
    if clean.startswith("```"):
        clean = clean.split("```")[1]
        if clean.startswith("json"):
            clean = clean[4:]
    clean = clean.strip()

    try:
        return json.loads(clean)
    except json.JSONDecodeError:
        logger.warning("Ollama returned non-JSON for video ideas")
        return []


async def score_lead(business: dict) -> dict:
    """
    Given raw business data, determine the best AI service to sell and score opportunity.
    Returns {"service": str, "score": int, "reason": str}
    """
    has_website = bool(business.get("website"))
    rating = business.get("rating", 0)
    reviews = business.get("review_count", 0)
    biz_type = business.get("business_type", "business")
    name = business.get("business_name", "Unknown")

    prompt = f"""You are an AI services sales consultant who helps small businesses grow.

Business info:
- Name: {name}
- Type: {biz_type}
- Has website: {has_website}
- Rating: {rating}/5
- Review count: {reviews}

AI services you can offer (you build these with AI tools):
- Professional Website (if no website or bad online presence)
- AI Customer Service Chatbot (answers FAQs, captures leads 24/7)
- Appointment Booking System (automated scheduling)
- Social Media Content Package (AI-generated posts/reels for 30 days)
- Review Generation System (follow-up automation to get more Google reviews)
- Local SEO Package (AI-optimized content to rank on Google Maps)

Task:
1. Pick the SINGLE best service for this business
2. Score the sales opportunity from 1-10 considering:
   - How badly they need it (higher need = higher score)
   - How likely a small business owner would pay for it
   - How impactful it would be for them
3. Write one sentence explaining why

Respond ONLY with valid JSON, no markdown:
{{"service": "...", "score": 7, "reason": "..."}}"""

    response = await generate(prompt)
    clean = response.strip()
    if clean.startswith("```"):
        clean = clean.split("```")[1]
        if clean.startswith("json"):
            clean = clean[4:]
    clean = clean.strip()

    try:
        return json.loads(clean)
    except json.JSONDecodeError:
        service = "Professional Website" if not has_website else "AI Customer Service Chatbot"
        return {"service": service, "score": 6, "reason": "Default scoring — LLM unavailable"}
