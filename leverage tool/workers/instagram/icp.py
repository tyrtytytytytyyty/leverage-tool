"""
ICP (Ideal Creator Profile) definition.
Single source of truth for what a good lead looks like.
Edit this file to change your targeting.
"""
import json
import os
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent.parent

# ── ICP Definition ────────────────────────────────────────────────────────────

ICP = {
    "niche":            "looksmaxxing / male self-improvement",
    "target_creator":   "male creator",
    "audience":         "males aged 18-30",

    # Offer types that signal monetization (good leads have these)
    "offer_keywords": [
        "coaching", "1:1", "skool", "whop", "discord", "mentorship",
        "program", "community", "course", "masterclass", "group coaching",
    ],

    # Content styles that fit the niche
    "content_styles": [
        "talking head", "transformation", "storytelling",
        "educational", "lifestyle", "glow up",
    ],

    # Niche keywords — bio/content should mention these
    "niche_keywords": [
        "looksmax", "looksmaxxing", "self improvement", "self-improvement",
        "confidence", "dating", "attraction", "glow up", "transformation",
        "fitness", "style", "mindset", "masculinity", "dating advice",
        "appearance", "looks", "physique", "charisma",
    ],

    # Follower range (sweet spot — accessible but has audience)
    "followers_min": 10_000,
    "followers_max": 1_000_000,

    # Opportunity signals — things that mean you can help them
    "opportunity_signals": [
        "weak funnel", "weak cta", "no cta", "weak editing",
        "poor audio", "low conversion", "no upsell", "just link in bio",
        "inconsistent posting", "no structured offer", "weak hooks",
        "no clear offer", "underperforming", "low engagement",
    ],
}


def load_seeds() -> list[str]:
    """Load seed creator usernames."""
    seeds_path = BASE_DIR / "data" / "instagram_seeds.json"
    if seeds_path.exists():
        with open(seeds_path, encoding="utf-8") as f:
            return json.load(f)
    return []


def load_candidates() -> list[dict]:
    """Load all candidate JSON files."""
    candidates_dir = BASE_DIR / "data" / "instagram_candidates"
    if not candidates_dir.exists():
        return []
    candidates = []
    for f in candidates_dir.glob("*.json"):
        try:
            with open(f, encoding="utf-8") as fp:
                data = json.load(fp)
                data["_file"] = str(f)
                candidates.append(data)
        except Exception:
            pass
    return candidates


def get_icp_summary() -> str:
    """Human-readable ICP for use in Ollama prompts."""
    return f"""Ideal Creator Profile (ICP):
- Niche: {ICP['niche']}
- Target: {ICP['target_creator']}
- Audience: {ICP['audience']}
- Offer types they should have: {', '.join(ICP['offer_keywords'][:6])}
- Content styles: {', '.join(ICP['content_styles'][:4])}
- Follower range: {ICP['followers_min']:,} – {ICP['followers_max']:,}
- Opportunity signals (reasons to reach out): {', '.join(ICP['opportunity_signals'][:5])}"""
