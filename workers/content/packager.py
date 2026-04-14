"""
Formats content ideas into Telegram-ready messages with approve/reject buttons.
Also saves packaged outputs to disk.
"""
import json
import os
import logging
from datetime import datetime
from config import OUTPUTS_DIR

logger = logging.getLogger(__name__)


def format_idea_message(idea: dict, index: int, total: int) -> str:
    """Format a single video idea as a Telegram message (Markdown)."""
    score = idea.get("score", "?")
    score_bar = "█" * int(score) + "░" * (10 - int(score)) if isinstance(score, int) else "N/A"

    lines = [
        f"🎬 *VIDEO IDEA {index}/{total}*",
        "─────────────────────────",
        f"*Niche:* {idea.get('niche', 'Unknown')}",
        f"*Format:* {idea.get('format', 'Unknown')}",
        "",
        f"*Title:*",
        f"`{idea.get('title', 'No title')}`",
        "",
        f"*Hook (opening line):*",
        f"_{idea.get('hook', 'No hook')}_",
        "",
        f"*Script Outline:*",
        idea.get('script_outline', 'No outline provided'),
        "",
        f"*Viral Score:* {score}/10  {score_bar}",
        f"*Trend:* {idea.get('trend_source', 'Unknown')}",
    ]
    return "\n".join(lines)


def format_niche_selection_message(niches: list[dict]) -> str:
    """Format niche suggestions for Telegram."""
    lines = [
        "🎯 *NICHE SELECTION — One-Time Setup*",
        "─────────────────────────────────────",
        "I pulled today's trends and found these 5 content niches.",
        "Reply with the *number* of the one you want (e.g. `2`).",
        "Your videos will always be in this niche going forward.",
        "",
    ]
    for i, n in enumerate(niches, 1):
        lines.append(f"*{i}.* {n['niche']}")
        lines.append(f"   _{n['why']}_")
        lines.append("")
    return "\n".join(lines)


def format_content_session_header(niche: str, count: int) -> str:
    date = datetime.now().strftime("%B %d, %Y")
    return (
        f"📦 *CONTENT PACKAGE — {date}*\n"
        f"Niche: *{niche}*\n"
        f"Ideas prepared: {count}\n"
        f"─────────────────────────\n"
        f"Review each idea below. Approve the ones you want to use."
    )


def save_ideas_to_disk(ideas: list[dict], job_id: int):
    """Save approved/prepared ideas as JSON for reference."""
    today = datetime.now().strftime("%Y-%m-%d")
    out_dir = os.path.join(OUTPUTS_DIR, "content", today)
    os.makedirs(out_dir, exist_ok=True)
    filepath = os.path.join(out_dir, f"job_{job_id}_ideas.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(ideas, f, indent=2)
    logger.info(f"Saved content package to {filepath}")
    return filepath
