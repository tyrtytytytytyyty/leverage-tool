"""
Model Benchmark — Leverage Tool
================================
Tests candidate Ollama models on the exact tasks the system runs:
  1. JSON reliability    (does it produce parseable JSON every time?)
  2. Video idea quality  (are the ideas actually good?)
  3. Lead scoring        (does it give useful service + score?)
  4. Veo prompt quality  (are the prompts cinematic and specific?)
  5. Speed               (seconds per task)

Run with:
    python test_models.py

Models are pulled automatically if not already downloaded.
Results are printed to terminal and saved to data/model_benchmark.json
"""

import asyncio
import httpx
import json
import time
import os
import sys
from datetime import datetime

# ── Models to test ────────────────────────────────────────────────────────────
# All fit within 12GB VRAM on RTX 4070 Ti
MODELS = [
    {"name": "llama3.2",        "label": "Llama 3.2 3B   (current default)"},
    {"name": "llama3.1:8b",     "label": "Llama 3.1 8B   (mid-tier)"},
    {"name": "mistral:7b",      "label": "Mistral 7B     (strong JSON)"},
    {"name": "gemma2:9b",       "label": "Gemma 2 9B     (Google, high quality)"},
    {"name": "qwen2.5:7b",      "label": "Qwen 2.5 7B    (best JSON reliability)"},
    {"name": "phi3.5",          "label": "Phi 3.5 Mini   (fast & lean)"},
]

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")

# ── Test prompts (same ones the real system uses) ─────────────────────────────

SYSTEM_IDEA_GEN = """You are a viral short-form video scriptwriter."""

PROMPT_IDEA_GEN = """Generate exactly 3 unique video ideas for TikTok/Instagram Reels.
Niche: AI productivity tips
Current trends: ChatGPT, automation, passive income, AI tools

Respond ONLY with valid JSON array, no markdown:
[
  {
    "title": "Short video title",
    "hook": "The first spoken or on-screen line (must be compelling)",
    "format": "One of: talking head, text-on-screen, listicle, story, comparison, reaction",
    "script_outline": "3-5 sentence outline of the full video flow"
  }
]"""

SYSTEM_LEAD_SCORE = """You are an AI services sales consultant who helps small businesses grow."""

PROMPT_LEAD_SCORE = """Business info:
- Name: Tony's Pizza
- Type: restaurant
- Has website: False
- Rating: 3.8/5
- Review count: 14

AI services you can offer:
- Professional Website
- AI Customer Service Chatbot
- Appointment Booking System
- Social Media Content Package
- Review Generation System
- Local SEO Package

Pick the SINGLE best service, score 1-10, write one sentence reason.
Respond ONLY with valid JSON, no markdown:
{"service": "...", "score": 7, "reason": "..."}"""

SYSTEM_VEO = """You are an expert at writing prompts for Google Veo, an AI video generation model.
Veo prompts work best when visually descriptive, include camera style, mood, lighting, and motion.
Output only the prompt text."""

PROMPT_VEO = """Convert this content idea into a Google Veo video generation prompt.
Niche: AI productivity tips
Title: 5 AI Tools That Replace Your Entire Team
Hook: You don't need employees anymore. These 5 tools do it all.
Format: listicle

Write a 2-4 sentence Veo prompt describing the VISUALS only. Output ONLY the prompt, nothing else."""

PROMPT_NICHE = """You are a content strategist specializing in AI-generated video content.

Current trending topics: ChatGPT, automation, passive income, side hustle, AI tools, productivity

Suggest exactly 5 specific content niches that work well for AI-generated videos.
Respond ONLY with valid JSON array, no markdown:
[{"niche": "...", "why": "..."}]"""


# ── Helpers ───────────────────────────────────────────────────────────────────

async def check_ollama() -> bool:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(f"{OLLAMA_HOST}/api/tags")
            return r.status_code == 200
    except Exception:
        return False


async def list_pulled_models() -> list[str]:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(f"{OLLAMA_HOST}/api/tags")
            data = r.json()
            return [m["name"].split(":")[0] + ":" + m["name"].split(":")[1] if ":" in m["name"]
                    else m["name"] for m in data.get("models", [])]
    except Exception:
        return []


async def pull_model(model_name: str):
    print(f"    Pulling {model_name}... (this may take a while)", end="", flush=True)
    async with httpx.AsyncClient(timeout=600.0) as client:
        async with client.stream("POST", f"{OLLAMA_HOST}/api/pull",
                                  json={"name": model_name, "stream": True}) as r:
            async for line in r.aiter_lines():
                if line:
                    try:
                        data = json.loads(line)
                        if data.get("status") == "success":
                            print(" done.")
                            return True
                    except Exception:
                        pass
    print(" done.")
    return True


async def run_prompt(model: str, prompt: str, system: str = None) -> tuple[str, float]:
    """Returns (response_text, seconds_taken)"""
    payload = {"model": model, "prompt": prompt, "stream": False}
    if system:
        payload["system"] = system

    start = time.time()
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            r = await client.post(f"{OLLAMA_HOST}/api/generate", json=payload)
            r.raise_for_status()
            elapsed = time.time() - start
            return r.json()["response"].strip(), elapsed
    except Exception as e:
        return f"ERROR: {e}", time.time() - start


def try_parse_json(text: str) -> tuple[bool, any]:
    """Try to parse JSON from model output, including markdown-wrapped output."""
    clean = text.strip()
    if clean.startswith("```"):
        parts = clean.split("```")
        for part in parts:
            part = part.strip()
            if part.startswith("json"):
                part = part[4:].strip()
            try:
                return True, json.loads(part)
            except Exception:
                pass
    try:
        return True, json.loads(clean)
    except Exception:
        pass
    # Try to find JSON within the text
    for start_char, end_char in [("[", "]"), ("{", "}")]:
        start_idx = clean.find(start_char)
        end_idx = clean.rfind(end_char)
        if start_idx != -1 and end_idx != -1:
            try:
                return True, json.loads(clean[start_idx:end_idx+1])
            except Exception:
                pass
    return False, None


def score_idea_quality(ideas: list) -> int:
    """0-10 score for idea output quality."""
    if not ideas or not isinstance(ideas, list):
        return 0
    score = 0
    for idea in ideas[:3]:
        if isinstance(idea, dict):
            if idea.get("title"): score += 1
            if idea.get("hook") and len(idea.get("hook", "")) > 20: score += 1
            if idea.get("format"): score += 1
            if idea.get("script_outline") and len(idea.get("script_outline", "")) > 30: score += 1
    return min(10, score)


def score_lead_quality(lead: dict) -> int:
    """0-10 score for lead scoring output quality."""
    if not isinstance(lead, dict):
        return 0
    score = 0
    if lead.get("service"): score += 3
    if isinstance(lead.get("score"), (int, float)) and 1 <= lead["score"] <= 10: score += 4
    if lead.get("reason") and len(lead.get("reason", "")) > 15: score += 3
    return score


def score_veo_quality(prompt: str) -> int:
    """0-10 score for Veo prompt quality."""
    if not prompt or len(prompt) < 20:
        return 0
    score = 5  # baseline
    visual_words = ["cinematic", "camera", "lighting", "shot", "motion", "slow", "aerial",
                    "close-up", "panning", "timelapse", "smooth", "dramatic", "golden",
                    "vertical", "tracking", "wide", "bokeh", "dynamic"]
    for word in visual_words:
        if word.lower() in prompt.lower():
            score += 1
    return min(10, score)


# ── Main benchmark ────────────────────────────────────────────────────────────

async def benchmark_model(model_name: str) -> dict:
    results = {
        "model": model_name,
        "tasks": {},
        "json_pass_rate": 0,
        "avg_quality": 0,
        "avg_speed": 0,
        "overall_score": 0,
    }

    tasks = [
        ("idea_gen",    PROMPT_IDEA_GEN,    SYSTEM_IDEA_GEN,   "json_array"),
        ("lead_score",  PROMPT_LEAD_SCORE,  SYSTEM_LEAD_SCORE, "json_object"),
        ("veo_prompt",  PROMPT_VEO,         SYSTEM_VEO,        "text"),
        ("niche_pick",  PROMPT_NICHE,       None,              "json_array"),
    ]

    json_passes = 0
    quality_scores = []
    speeds = []

    for task_name, prompt, system, output_type in tasks:
        response, elapsed = await run_prompt(model_name, prompt, system)
        task_result = {"raw": response[:300], "seconds": round(elapsed, 1), "quality": 0}

        if "ERROR" in response:
            task_result["status"] = "error"
        elif output_type in ("json_array", "json_object"):
            ok, parsed = try_parse_json(response)
            task_result["json_valid"] = ok
            if ok:
                json_passes += 1
                task_result["status"] = "pass"
                if task_name == "idea_gen":
                    q = score_idea_quality(parsed)
                    task_result["quality"] = q
                    task_result["parsed_sample"] = {
                        "title": parsed[0].get("title", "") if parsed else "",
                        "hook": parsed[0].get("hook", "")[:80] if parsed else "",
                    }
                elif task_name == "lead_score":
                    q = score_lead_quality(parsed)
                    task_result["quality"] = q
                    task_result["parsed_sample"] = parsed
                elif task_name == "niche_pick":
                    q = min(10, len(parsed) * 2) if isinstance(parsed, list) else 0
                    task_result["quality"] = q
                    task_result["parsed_sample"] = [n.get("niche", "") for n in parsed[:3]] if parsed else []
            else:
                task_result["status"] = "json_fail"
                task_result["quality"] = 0
        else:
            # Text output (veo prompt)
            task_result["status"] = "pass"
            q = score_veo_quality(response)
            task_result["quality"] = q
            task_result["parsed_sample"] = response[:150]

        quality_scores.append(task_result["quality"])
        speeds.append(elapsed)
        results["tasks"][task_name] = task_result

    total_json_tasks = 3  # idea_gen, lead_score, niche_pick
    results["json_pass_rate"] = round(json_passes / total_json_tasks * 100)
    results["avg_quality"] = round(sum(quality_scores) / len(quality_scores), 1)
    results["avg_speed"] = round(sum(speeds) / len(speeds), 1)

    # Overall score: JSON reliability matters most (40%), quality (40%), speed bonus (20%)
    json_score = results["json_pass_rate"] / 10  # 0-10
    quality_score = results["avg_quality"]       # 0-10
    speed_score = max(0, 10 - (results["avg_speed"] / 6))  # faster = higher, caps at 60s
    results["overall_score"] = round((json_score * 0.4) + (quality_score * 0.4) + (speed_score * 0.2), 1)

    return results


def print_results(all_results: list[dict]):
    print("\n" + "═"*70)
    print("  BENCHMARK RESULTS")
    print("═"*70)

    sorted_results = sorted(all_results, key=lambda x: x["overall_score"], reverse=True)

    for rank, r in enumerate(sorted_results, 1):
        model = r["model"]
        label = next((m["label"] for m in MODELS if m["name"] == model), model)
        print(f"\n{'🥇' if rank==1 else '🥈' if rank==2 else '🥉' if rank==3 else f'#{rank} '} {label}")
        print(f"   Overall Score:   {r['overall_score']}/10")
        print(f"   JSON Reliability: {r['json_pass_rate']}%  (critical — bad JSON breaks pipelines)")
        print(f"   Output Quality:   {r['avg_quality']}/10")
        print(f"   Avg Speed:        {r['avg_speed']}s per task")

        tasks = r["tasks"]
        print(f"\n   Task breakdown:")
        for task_name, task in tasks.items():
            status_icon = "✅" if task.get("status") == "pass" else "❌"
            print(f"     {status_icon} {task_name:<12} quality={task['quality']}/10  speed={task['seconds']}s")
            if task.get("parsed_sample"):
                sample = task["parsed_sample"]
                if isinstance(sample, dict):
                    print(f"        → service={sample.get('service','')}  score={sample.get('score','')}")
                elif isinstance(sample, list):
                    print(f"        → {', '.join(str(s) for s in sample[:2])}")
                elif isinstance(sample, str):
                    print(f"        → {sample[:80]}...")

    print("\n" + "─"*70)
    winner = sorted_results[0]
    winner_label = next((m["label"] for m in MODELS if m["name"] == winner["model"]), winner["model"])
    print(f"\n  RECOMMENDATION: {winner_label}")
    print(f"\n  To switch, update your .env:")
    print(f"    OLLAMA_MODEL={winner['model']}")
    print(f"\n  Or try the runner-up for faster speeds if the winner is slow:")
    if len(sorted_results) > 1:
        runner = sorted_results[1]
        print(f"    OLLAMA_MODEL={runner['model']}")
    print("─"*70 + "\n")


async def main():
    print("\n" + "═"*70)
    print("  LEVERAGE TOOL — MODEL BENCHMARK")
    print("  Testing models on real system tasks")
    print("═"*70 + "\n")

    # Check Ollama is running
    if not await check_ollama():
        print("❌ Ollama is not running.")
        print("   Start it with:  ollama serve")
        sys.exit(1)

    print("✅ Ollama is running\n")

    # Check which models are already pulled
    pulled = await list_pulled_models()
    print(f"Models already downloaded: {', '.join(pulled) if pulled else 'none'}\n")

    # Pull missing models
    for model_info in MODELS:
        name = model_info["name"]
        base = name.split(":")[0]
        already_have = any(base in p for p in pulled) or name in pulled
        if not already_have:
            print(f"  Need to pull: {name}")
            await pull_model(name)
        else:
            print(f"  Already have: {name}")

    print(f"\nRunning benchmark on {len(MODELS)} models...\n")
    print("This takes 5-15 minutes depending on hardware. Grab a coffee.\n")

    all_results = []
    for i, model_info in enumerate(MODELS, 1):
        name = model_info["name"]
        label = model_info["label"]
        print(f"[{i}/{len(MODELS)}] Testing {label}...")
        result = await benchmark_model(name)
        all_results.append(result)
        print(f"   Done — overall score: {result['overall_score']}/10  "
              f"JSON: {result['json_pass_rate']}%  "
              f"Speed: {result['avg_speed']}s avg")

    # Save results
    os.makedirs("data", exist_ok=True)
    output_path = os.path.join("data", "model_benchmark.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump({
            "run_at": datetime.now().isoformat(),
            "results": all_results,
        }, f, indent=2)
    print(f"\nFull results saved to: {output_path}")

    print_results(all_results)


if __name__ == "__main__":
    asyncio.run(main())
