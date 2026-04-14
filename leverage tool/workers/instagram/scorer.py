"""
Scores Instagram creator candidates using Ollama.
Replaces the old rule-based score.py with intelligent, unique analysis per creator.

Output per creator:
  - score: 1-10
  - tier: HOT / MAYBE / SKIP
  - fit_reasons: why they match the ICP
  - weakness: their main funnel/content gap
  - outreach_angle: specific first message angle (not generic)
  - dm_draft: optional draft first message
"""
import json
import logging
from workers.instagram.icp import ICP, get_icp_summary, load_seeds
from reasoning import ollama_client

logger = logging.getLogger(__name__)


def rule_prefilter(candidate: dict) -> tuple[bool, list[str]]:
    """
    Fast rule-based pre-filter before calling Ollama.
    Returns (passes_filter, reasons_list).
    Skips obvious non-matches to save GPU time.
    """
    reasons = []
    followers = candidate.get("followers", 0)
    bio = (candidate.get("bio", "") + " " + candidate.get("offer", "")).lower()
    notes = " ".join(candidate.get("notes", [])).lower()
    content_styles = [s.lower() for s in candidate.get("content_style", [])]

    # Hard disqualifiers
    if followers > 0 and followers < ICP["followers_min"]:
        return False, ["follower count too low"]
    if followers > ICP["followers_max"] * 2:
        return False, ["follower count too high (out of reach)"]

    # Positive signals
    niche_hit = any(kw in bio for kw in ICP["niche_keywords"])
    offer_hit = any(kw in bio for kw in ICP["offer_keywords"])
    style_hit = any(s in content_styles for s in ICP["content_styles"])
    opportunity_hit = any(sig in notes for sig in ICP["opportunity_signals"])

    if niche_hit:
        reasons.append("niche match")
    if offer_hit:
        reasons.append("has monetization")
    if style_hit:
        reasons.append("content style match")
    if opportunity_hit:
        reasons.append("funnel opportunity")

    # Must have at least niche OR offer signal to pass pre-filter
    passes = niche_hit or offer_hit or len(reasons) >= 2
    return passes, reasons


async def score_creator(candidate: dict, seed_names: list[str] = None) -> dict:
    """
    Use Ollama to produce a deep, unique analysis of one creator.
    Returns enriched candidate dict with scoring fields added.
    """
    username = candidate.get("username", "unknown")
    followers = candidate.get("followers", 0)
    bio = candidate.get("bio", "")
    offer = candidate.get("offer", "")
    content_styles = ", ".join(candidate.get("content_style", [])) or "unknown"
    posting = candidate.get("posting_frequency", "unknown")
    notes = candidate.get("notes", [])
    notes_text = "\n".join(f"  - {n}" for n in notes) if notes else "  - none available"

    seeds_text = ", ".join(f"@{s}" for s in (seed_names or [])[:5])
    icp_text = get_icp_summary()

    prompt = f"""You are an expert at identifying Instagram creator partnership opportunities.

{icp_text}

Known good seed creators (already approved): {seeds_text or 'none yet'}

Now analyze this creator candidate:
───────────────────────────────
Username: @{username}
Followers: {followers:,}
Bio: {bio or 'not available'}
Current offer: {offer or 'not clear'}
Content style: {content_styles}
Posting frequency: {posting}
Observer notes:
{notes_text}
───────────────────────────────

Tasks:
1. Score this creator 1-10 for ICP fit (10 = perfect match, 1 = completely wrong)
2. Identify their single biggest funnel or content weakness (be specific, not generic)
3. Write the specific outreach angle — what unique insight can you lead with?
4. Write a short, natural first DM draft (2-3 sentences max, no cringe, no emojis overload)
5. Decide their tier: HOT (8-10), MAYBE (5-7), or SKIP (1-4)

Rules:
- Be specific to THIS creator, not generic
- The weakness and angle must be unique to their situation
- The DM should feel like it comes from someone who actually watched their content
- Do NOT make up stats you don't know
- If info is limited, say so and score conservatively

Respond ONLY with valid JSON, no markdown:
{{
  "score": 7,
  "tier": "MAYBE",
  "fit_reasons": ["has skool community", "looksmaxxing niche", "weak funnel"],
  "weakness": "Specific weakness here",
  "outreach_angle": "Specific angle here",
  "dm_draft": "Hey [name], noticed your content on [specific thing]..."
}}"""

    try:
        response = await ollama_client.generate(prompt)
        clean = response.strip()
        if clean.startswith("```"):
            clean = clean.split("```")[1]
            if clean.startswith("json"):
                clean = clean[4:].strip()
        result = json.loads(clean)

        candidate["score"] = int(result.get("score", 5))
        candidate["tier"] = result.get("tier", "MAYBE")
        candidate["fit_reasons"] = result.get("fit_reasons", [])
        candidate["weakness"] = result.get("weakness", "")
        candidate["outreach_angle"] = result.get("outreach_angle", "")
        candidate["dm_draft"] = result.get("dm_draft", "")
        candidate["scored_by"] = "ollama"

    except Exception as e:
        logger.warning(f"Ollama scoring failed for @{username}: {e} — using rule-based fallback")
        _, reasons = rule_prefilter(candidate)
        score = 4 + len(reasons)
        candidate["score"] = min(10, score)
        candidate["tier"] = "HOT" if score >= 8 else "MAYBE" if score >= 5 else "SKIP"
        candidate["fit_reasons"] = reasons
        candidate["weakness"] = "Manual review needed — AI scoring unavailable"
        candidate["outreach_angle"] = "Review profile manually before reaching out"
        candidate["dm_draft"] = ""
        candidate["scored_by"] = "rules"

    return candidate


async def run_scoring_pipeline(candidates: list[dict]) -> dict[str, list[dict]]:
    """
    Score all candidates. Pre-filter first to skip obvious non-matches.
    Returns {"HOT": [...], "MAYBE": [...], "SKIP": [...]}
    """
    seed_names = load_seeds()
    results = {"HOT": [], "MAYBE": [], "SKIP": []}

    qualified = []
    for c in candidates:
        passes, _ = rule_prefilter(c)
        if passes:
            qualified.append(c)
        else:
            c["score"] = 1
            c["tier"] = "SKIP"
            c["fit_reasons"] = ["did not pass pre-filter"]
            c["weakness"] = ""
            c["outreach_angle"] = ""
            c["dm_draft"] = ""
            results["SKIP"].append(c)

    logger.info(f"{len(qualified)} candidates pass pre-filter, {len(candidates)-len(qualified)} skipped")

    # Score qualified candidates with Ollama (sequential to avoid VRAM pressure)
    for c in qualified:
        scored = await score_creator(c, seed_names)
        tier = scored.get("tier", "MAYBE")
        if tier not in results:
            tier = "MAYBE"
        results[tier].append(scored)

    # Sort each tier by score descending
    for tier in results:
        results[tier].sort(key=lambda x: x.get("score", 0), reverse=True)

    hot = len(results["HOT"])
    maybe = len(results["MAYBE"])
    skip = len(results["SKIP"])
    logger.info(f"Scoring complete — HOT: {hot}, MAYBE: {maybe}, SKIP: {skip}")

    return results
