"""
Converts an approved video idea into an optimized Google Veo prompt.
Veo responds best to cinematic, descriptive prompts with style/mood direction.
"""
import logging
from reasoning import ollama_client

logger = logging.getLogger(__name__)


async def generate_veo_prompt(idea: dict) -> str:
    """
    Takes an approved content idea and generates a Veo-optimized video prompt.
    Returns the prompt string ready to paste into Veo.
    """
    title = idea.get("title", "")
    hook = idea.get("hook", "")
    script_outline = idea.get("script_outline", "")
    format_ = idea.get("format", "")
    niche = idea.get("niche", "")

    system = """You are an expert at writing prompts for Google Veo, an AI video generation model.

Veo prompts work best when they are:
- Visually descriptive (describe what is SEEN on screen, not what is said)
- Include camera style: cinematic, close-up, aerial, tracking shot, etc.
- Include mood/lighting: golden hour, dramatic lighting, moody, bright and clean, etc.
- Include motion: slow motion, timelapse, fast cuts, smooth panning, etc.
- Are 2-4 sentences max
- Focus on VISUALS, not narration

The video is for TikTok/Instagram Reels (vertical format, 9:16, 15-60 seconds)."""

    prompt = f"""Convert this content idea into a Google Veo video generation prompt.

Content idea:
- Niche: {niche}
- Title: {title}
- Hook: {hook}
- Format: {format_}
- Script outline: {script_outline}

Write a single Veo prompt (2-4 sentences) that describes the VISUALS for this video.
The prompt should describe what appears on screen to match the hook and niche.
Output ONLY the prompt text, nothing else."""

    try:
        veo_prompt = await ollama_client.generate(prompt, system=system)
        # Clean up any quotes or extra formatting the model might add
        veo_prompt = veo_prompt.strip().strip('"').strip("'")
        logger.info(f"Generated Veo prompt for: {title}")
        return veo_prompt
    except Exception as e:
        logger.error(f"Failed to generate Veo prompt: {e}")
        # Fallback: basic prompt from the hook
        return f"Cinematic vertical video, {niche} content. {hook} Smooth camera movement, professional lighting, TikTok style."
