"""
Formats scored Instagram leads into Telegram messages.
Also runs the full pipeline: discover → score → package → save.
"""
import json
import os
import logging
from datetime import datetime
from pathlib import Path

from database.db import save_lead
from workers.instagram.discover import discover_creators, load_all_candidates_for_scoring
from workers.instagram.scorer import run_scoring_pipeline
from config import OUTPUTS_DIR

logger = logging.getLogger(__name__)

TIER_ICONS = {"HOT": "🔥", "MAYBE": "🟡", "SKIP": "⚫"}
TIER_LABELS = {"HOT": "HOT LEADS", "MAYBE": "WORTH A LOOK", "SKIP": "SKIP"}


def format_creator_card(creator: dict, index: int) -> str:
    """Format one creator as a Telegram message card."""
    username = creator.get("username", "unknown")
    followers = creator.get("followers", 0)
    offer = creator.get("offer") or "unclear"
    score = creator.get("score", 0)
    tier = creator.get("tier", "MAYBE")
    fit_reasons = creator.get("fit_reasons", [])
    weakness = creator.get("weakness", "")
    outreach_angle = creator.get("outreach_angle", "")
    dm_draft = creator.get("dm_draft", "")
    icon = TIER_ICONS.get(tier, "🟡")

    followers_str = f"{followers/1000:.0f}K" if followers >= 1000 else str(followers) if followers else "?"
    score_bar = "█" * score + "░" * (10 - score)

    lines = [
        f"{icon} *@{username}*",
        f"─────────────────────────",
        f"👥 {followers_str} followers  |  📦 {offer}",
        f"📈 Score: {score}/10  {score_bar}",
    ]

    if fit_reasons:
        lines.append(f"✅ Fit: {', '.join(fit_reasons[:3])}")

    if weakness:
        lines.append(f"⚠️ Weakness: _{weakness}_")

    if outreach_angle:
        lines.append(f"💡 Angle: _{outreach_angle}_")

    if dm_draft:
        lines.append(f"\n📩 *Draft DM:*")
        lines.append(f'`{dm_draft}`')

    return "\n".join(lines)


def format_instagram_report_header(tier_counts: dict, run_date: str) -> str:
    hot = tier_counts.get("HOT", 0)
    maybe = tier_counts.get("MAYBE", 0)
    return (
        f"📱 *INSTAGRAM CREATOR LEADS — {run_date}*\n"
        f"═══════════════════════════════════\n"
        f"🔥 Hot leads: {hot}    🟡 Maybe: {maybe}\n"
        f"Niche: looksmaxxing / male self-improvement\n"
        f"─────────────────────────────────────\n"
        f"_Review each lead. You handle the DMs — I handle the finding._"
    )


def format_compact_instagram_summary(tiered: dict) -> str:
    """Short format for noon bundle."""
    hot = tiered.get("HOT", [])
    maybe = tiered.get("MAYBE", [])
    if not hot and not maybe:
        return "_No Instagram leads today._"
    lines = ["*Instagram Creator Leads:*"]
    for c in hot[:5]:
        lines.append(f"  🔥 @{c.get('username','')} — {c.get('offer','?')} [{c.get('score','?')}/10]")
    for c in maybe[:3]:
        lines.append(f"  🟡 @{c.get('username','')} — {c.get('offer','?')} [{c.get('score','?')}/10]")
    return "\n".join(lines)


def save_results(tiered: dict, job_id: int):
    """Save scored results to disk."""
    today = datetime.now().strftime("%Y-%m-%d")
    out_dir = os.path.join(OUTPUTS_DIR, "instagram", today)
    os.makedirs(out_dir, exist_ok=True)
    filepath = os.path.join(out_dir, f"job_{job_id}_instagram_leads.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(tiered, f, indent=2)
    logger.info(f"Instagram leads saved to {filepath}")
    return filepath


async def run_instagram_pipeline(job_id: int) -> dict:
    """
    Full pipeline:
    1. Discover new candidates
    2. Load all candidates (existing + new)
    3. Score with Ollama
    4. Save to DB and disk
    5. Return tiered results
    """
    logger.info("Running Instagram creator lead pipeline")

    # Step 1: Discover new candidates
    new_found = await discover_creators(max_new=10)
    if new_found:
        logger.info(f"Discovered {len(new_found)} new candidates")
    else:
        logger.info("No new candidates discovered — scoring existing ones")

    # Step 2: Load all candidates
    all_candidates = await load_all_candidates_for_scoring()
    if not all_candidates:
        logger.warning("No candidates to score")
        return {"HOT": [], "MAYBE": [], "SKIP": []}

    # Step 3: Score
    tiered = await run_scoring_pipeline(all_candidates)

    # Step 4: Save to database
    for tier, creators in tiered.items():
        for creator in creators:
            await save_lead(job_id, {
                "business_name": f"@{creator.get('username', '')}",
                "business_type": "instagram_creator",
                "location": "Instagram",
                "website": f"https://instagram.com/{creator.get('username','')}",
                "phone": "",
                "rating": creator.get("score", 0),
                "review_count": creator.get("followers", 0),
                "service_opportunity": creator.get("outreach_angle", ""),
                "opportunity_score": creator.get("score", 0),
                "notes": json.dumps({
                    "tier": tier,
                    "fit_reasons": creator.get("fit_reasons", []),
                    "weakness": creator.get("weakness", ""),
                    "dm_draft": creator.get("dm_draft", ""),
                }),
            })

    # Step 5: Save to disk
    save_results(tiered, job_id)

    return tiered
