"""
Scores leads and identifies the best AI service to pitch.
Uses rule-based pre-scoring + Ollama for service recommendation.
"""
import logging
from reasoning import ollama_client

logger = logging.getLogger(__name__)


def rule_based_score(biz: dict) -> int:
    """
    Fast heuristic scoring before calling Ollama.
    Returns 0-10.
    """
    score = 5  # baseline

    has_website = biz.get("has_website", False)
    has_chatbot = biz.get("has_chatbot", False)
    looks_modern = biz.get("looks_modern", False)
    rating = biz.get("rating", 0) or 0
    reviews = biz.get("review_count", 0) or 0

    # No website = huge opportunity (can sell website)
    if not has_website:
        score += 3
    elif not looks_modern:
        score += 1  # outdated site = redesign opportunity

    # No chatbot = chatbot opportunity
    if not has_chatbot:
        score += 1

    # Few reviews = review generation opportunity + easier to approach
    if reviews < 20:
        score += 1
    elif reviews > 200:
        score -= 1  # Bigger business, harder to close

    # Good rating = they care about quality, more likely to invest
    if rating >= 4.0:
        score += 1

    return max(1, min(10, score))


async def score_leads(raw_leads: list[dict]) -> list[dict]:
    """
    Score all leads using rule-based pre-filter + Ollama service recommendation.
    Returns leads sorted by opportunity_score descending.
    """
    scored = []

    for biz in raw_leads:
        # Rule-based pre-score
        pre_score = rule_based_score(biz)

        # Only call Ollama for leads worth analyzing (saves GPU time)
        if pre_score >= 5:
            try:
                ollama_result = await ollama_client.score_lead(biz)
                service = ollama_result.get("service", "AI Service")
                score = ollama_result.get("score", pre_score)
                notes = ollama_result.get("reason", "")
            except Exception as e:
                logger.warning(f"Ollama scoring failed for {biz.get('business_name')}: {e}")
                service = _default_service(biz)
                score = pre_score
                notes = "Scored by rules (Ollama unavailable)"
        else:
            service = _default_service(biz)
            score = pre_score
            notes = "Low opportunity — skipped AI scoring"

        biz["service_opportunity"] = service
        biz["opportunity_score"] = score
        biz["notes"] = notes
        scored.append(biz)

    # Sort: highest score first, filter out very low scores
    scored.sort(key=lambda x: x["opportunity_score"], reverse=True)
    qualified = [b for b in scored if b["opportunity_score"] >= 5]

    logger.info(f"Scored {len(scored)} leads, {len(qualified)} qualified (score >= 5)")
    return qualified


def _default_service(biz: dict) -> str:
    """Fallback service selection using simple rules."""
    if not biz.get("has_website"):
        return "Professional Website"
    if not biz.get("has_chatbot"):
        return "AI Customer Service Chatbot"
    if (biz.get("review_count") or 0) < 20:
        return "Review Generation System"
    return "Social Media Content Package"
