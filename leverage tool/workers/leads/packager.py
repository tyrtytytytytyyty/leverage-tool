"""
Packages scored leads into Telegram-ready messages.
Also runs the full pipeline: scrape → score → save → format.
"""
import json
import os
import logging
from datetime import datetime
from database.db import save_lead
from workers.leads.scraper import scrape_leads
from workers.leads.scorer import score_leads
from config import OUTPUTS_DIR, LEADS_LOCATION, LEADS_CATEGORIES, LEADS_PER_CATEGORY

logger = logging.getLogger(__name__)

SCORE_BARS = {
    10: "██████████", 9: "█████████░", 8: "████████░░",
    7: "███████░░░", 6: "██████░░░░", 5: "█████░░░░░",
    4: "████░░░░░░", 3: "███░░░░░░░", 2: "██░░░░░░░░", 1: "█░░░░░░░░░",
}


def format_lead_message(lead: dict, index: int, total: int) -> str:
    score = lead.get("opportunity_score", 0)
    bar = SCORE_BARS.get(score, "░░░░░░░░░░")

    rating = lead.get("rating", 0) or 0
    reviews = lead.get("review_count", 0) or 0
    website = lead.get("website", "")
    has_chatbot = lead.get("has_chatbot", False)

    lines = [
        f"📊 *LEAD {index}/{total}*",
        "─────────────────────────",
        f"🏢 *{lead.get('business_name', 'Unknown')}*",
        f"📍 {lead.get('location', 'Unknown')} — {lead.get('business_type', '')}",
        "",
        f"💡 *Service to pitch:* {lead.get('service_opportunity', 'Unknown')}",
        f"📈 *Opportunity Score:* {score}/10  {bar}",
        "",
        f"🌐 Website: {'✅' if website else '❌ None'}",
        f"🤖 Chatbot: {'✅' if has_chatbot else '❌ None'}",
        f"⭐ Rating: {rating}/5 ({reviews} reviews)",
    ]

    if lead.get("phone"):
        lines.append(f"📞 {lead['phone']}")

    if lead.get("notes"):
        lines.append(f"\n_{lead['notes']}_")

    return "\n".join(lines)


def format_lead_report_header(count: int, location: str) -> str:
    date = datetime.now().strftime("%B %d, %Y")
    return (
        f"📋 *LEAD REPORT — {date}*\n"
        f"📍 Location: *{location}*\n"
        f"Qualified leads: {count}\n"
        f"─────────────────────────\n"
        f"Review each lead. These are businesses that need services you can build with AI."
    )


def format_compact_lead_list(leads: list[dict]) -> str:
    """Compact format for noon bundle summary."""
    if not leads:
        return "_No leads generated today._"
    lines = ["*Today's Leads:*"]
    for lead in leads[:10]:
        score = lead.get("opportunity_score", 0)
        lines.append(
            f"• {lead.get('business_name', '?')} — "
            f"{lead.get('service_opportunity', '?')} "
            f"[{score}/10]"
        )
    return "\n".join(lines)


def save_leads_to_disk(leads: list[dict], job_id: int):
    today = datetime.now().strftime("%Y-%m-%d")
    out_dir = os.path.join(OUTPUTS_DIR, "leads", today)
    os.makedirs(out_dir, exist_ok=True)
    filepath = os.path.join(out_dir, f"job_{job_id}_leads.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(leads, f, indent=2)
    logger.info(f"Saved leads to {filepath}")
    return filepath


async def run_lead_pipeline(job_id: int) -> list[dict]:
    """
    Full lead pipeline:
    1. Scrape businesses
    2. Score them
    3. Save to database
    4. Return scored list
    """
    location = LEADS_LOCATION
    if not location:
        logger.error("LEADS_LOCATION not set in .env")
        return []

    logger.info(f"Running lead pipeline for {location}")

    # Scrape
    raw = await scrape_leads(location, LEADS_CATEGORIES, LEADS_PER_CATEGORY)
    if not raw:
        logger.warning("No raw leads returned from scraper")
        return []

    # Score
    scored = await score_leads(raw)

    # Save to database
    for lead in scored:
        lead_id = await save_lead(job_id, lead)
        lead["db_id"] = lead_id

    # Save to disk
    if scored:
        save_leads_to_disk(scored, job_id)

    logger.info(f"Lead pipeline complete: {len(scored)} qualified leads")
    return scored
