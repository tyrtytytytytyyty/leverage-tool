"""
Playwright automation for Google Opal (opal.google).

How it works:
  - Opal is a no-code AI workflow builder. You describe an app in plain English,
    Opal builds a workflow using Gemini + Veo + Imagen nodes, you run it with a prompt.
  - We save your Opal workflow URL once, then reuse it every time.

First-time setup (run once):
  python setup_opal.py

Every run after that is fully automatic.
"""
import asyncio
import os
import logging
from playwright.async_api import async_playwright
from telegram.constants import ParseMode

logger = logging.getLogger(__name__)

SESSION_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "browser_session")
DOWNLOADS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "outputs", "content", "videos")
OPAL_URL_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "opal_workflow_url.txt")

OPAL_HOME = "https://opal.google/"


def get_saved_workflow_url() -> str | None:
    if os.path.exists(OPAL_URL_FILE):
        with open(OPAL_URL_FILE, encoding="utf-8") as f:
            url = f.read().strip()
            return url if url else None
    return None


def save_workflow_url(url: str):
    os.makedirs(os.path.dirname(OPAL_URL_FILE), exist_ok=True)
    with open(OPAL_URL_FILE, "w", encoding="utf-8") as f:
        f.write(url.strip())
    logger.info(f"Opal workflow URL saved: {url}")


async def generate_video(veo_prompt: str, idea_title: str) -> str | None:
    """
    Opens the saved Opal workflow, enters the video prompt, generates and downloads the video.
    Returns local file path or None if failed.
    """
    os.makedirs(DOWNLOADS_DIR, exist_ok=True)

    workflow_url = get_saved_workflow_url()
    if not workflow_url:
        logger.error("No Opal workflow URL saved. Run setup_opal.py first.")
        return None

    if not os.path.exists(SESSION_DIR):
        logger.error("No browser session. Run setup_opal.py first.")
        return None

    async with async_playwright() as p:
        browser = await p.chromium.launch_persistent_context(
            SESSION_DIR,
            headless=True,
            viewport={"width": 1280, "height": 900},
            accept_downloads=True,
        )

        try:
            page = await browser.new_page()
            logger.info(f"Opening Opal workflow for: {idea_title}")
            await page.goto(workflow_url, timeout=30000)
            await page.wait_for_timeout(4000)

            # Check for login redirect
            if "accounts.google.com" in page.url:
                logger.error("Session expired — run setup_opal.py again to re-login")
                await browser.close()
                return None

            # Find the text/prompt input field in the Opal workflow
            input_selectors = [
                "textarea",
                "input[type='text']",
                "[contenteditable='true']",
                "[role='textbox']",
                "[placeholder*='prompt']",
                "[placeholder*='describe']",
                "[placeholder*='Enter']",
            ]

            prompt_field = None
            for selector in input_selectors:
                try:
                    el = await page.wait_for_selector(selector, timeout=4000)
                    if el:
                        prompt_field = el
                        break
                except Exception:
                    continue

            if not prompt_field:
                logger.error("Could not find prompt input in Opal workflow. UI may have changed.")
                await browser.close()
                return None

            await prompt_field.click()
            await prompt_field.fill("")
            await prompt_field.type(veo_prompt, delay=25)
            logger.info("Prompt entered into Opal workflow")
            await page.wait_for_timeout(500)

            # Click the Generate / Run button
            run_selectors = [
                "button:has-text('Generate')",
                "button:has-text('Run')",
                "button:has-text('Create')",
                "button[aria-label*='Generate']",
                "button[aria-label*='Run']",
                "[data-testid='run-button']",
                "[data-testid='generate-button']",
            ]

            run_btn = None
            for selector in run_selectors:
                try:
                    el = await page.wait_for_selector(selector, timeout=3000)
                    if el:
                        run_btn = el
                        break
                except Exception:
                    continue

            if not run_btn:
                logger.error("Could not find Run/Generate button in Opal. UI may have changed.")
                await browser.close()
                return None

            await run_btn.click()
            logger.info("Generation started — waiting for Opal/Veo to produce video...")

            # Wait for a video element or download button to appear
            # Opal typically takes 2-5 minutes for Veo video generation
            video_selectors = [
                "video",
                "button:has-text('Download')",
                "a[download]",
                "[aria-label*='Download']",
                "[data-testid='download']",
            ]

            video_element = None
            for attempt in range(36):  # Up to 6 minutes (36 × 10s)
                await page.wait_for_timeout(10000)
                for selector in video_selectors:
                    try:
                        el = await page.query_selector(selector)
                        if el:
                            video_element = el
                            break
                    except Exception:
                        continue
                if video_element:
                    logger.info(f"Video ready after ~{(attempt+1)*10}s")
                    break
                logger.info(f"Still generating... ({(attempt+1)*10}s elapsed)")

            if not video_element:
                logger.error("Opal video generation timed out.")
                await browser.close()
                return None

            # Download the video
            safe_title = "".join(c for c in idea_title if c.isalnum() or c in " -_")[:50].strip()
            output_path = os.path.join(DOWNLOADS_DIR, f"{safe_title}.mp4")

            tag = await video_element.evaluate("el => el.tagName.toLowerCase()")

            if tag in ("button", "a"):
                # Click download button/link
                try:
                    async with page.expect_download(timeout=90000) as dl_info:
                        await video_element.click()
                    download = await dl_info.value
                    await download.save_as(output_path)
                    logger.info(f"Video downloaded to: {output_path}")
                    await browser.close()
                    return output_path
                except Exception as e:
                    logger.error(f"Download click failed: {e}")

            elif tag == "video":
                # Extract src and download directly
                src = await video_element.get_attribute("src")
                if src and src.startswith("http"):
                    import httpx
                    async with httpx.AsyncClient(timeout=120.0) as client:
                        r = await client.get(src)
                        with open(output_path, "wb") as f:
                            f.write(r.content)
                    logger.info(f"Video saved to: {output_path}")
                    await browser.close()
                    return output_path
                elif src and src.startswith("blob:"):
                    # blob URLs need JS extraction
                    video_data = await page.evaluate("""
                        async (videoEl) => {
                            const response = await fetch(videoEl.src);
                            const blob = await response.blob();
                            const reader = new FileReader();
                            return new Promise(resolve => {
                                reader.onload = () => resolve(reader.result);
                                reader.readAsDataURL(blob);
                            });
                        }
                    """, video_element)
                    if video_data and "," in video_data:
                        import base64
                        b64 = video_data.split(",", 1)[1]
                        with open(output_path, "wb") as f:
                            f.write(base64.b64decode(b64))
                        logger.info(f"Video (blob) saved to: {output_path}")
                        await browser.close()
                        return output_path

            await browser.close()
            return None

        except Exception as e:
            logger.exception(f"Opal automation error: {e}")
            try:
                await browser.close()
            except Exception:
                pass
            return None


async def run_opal_for_idea(idea: dict, app) -> str | None:
    """
    Full pipeline: approved idea → Opal prompt → generate video → download → send to Telegram.
    """
    from workers.content.veo_prompter import generate_veo_prompt
    import config

    idea_title = idea.get("title", "video")
    veo_prompt = await generate_veo_prompt(idea)

    await app.bot.send_message(
        chat_id=config.TELEGRAM_CHAT_ID,
        text=(
            f"🎬 *Generating video via Opal...*\n"
            f"_{idea_title}_\n\n"
            f"*Prompt:*\n`{veo_prompt}`\n\n"
            f"Takes 2-5 minutes. I'll send you the video when it's done."
        ),
        parse_mode=ParseMode.MARKDOWN,
    )

    video_path = await generate_video(veo_prompt, idea_title)

    if video_path and os.path.exists(video_path):
        await app.bot.send_message(
            chat_id=config.TELEGRAM_CHAT_ID,
            text=f"✅ *Video ready:* _{idea_title}_",
            parse_mode=ParseMode.MARKDOWN,
        )
        try:
            with open(video_path, "rb") as f:
                await app.bot.send_video(
                    chat_id=config.TELEGRAM_CHAT_ID,
                    video=f,
                    caption=f"*{idea_title}*\nHook: _{idea.get('hook', '')}_",
                    parse_mode=ParseMode.MARKDOWN,
                )
        except Exception:
            await app.bot.send_message(
                chat_id=config.TELEGRAM_CHAT_ID,
                text=f"Video saved (too large for Telegram):\n`{video_path}`",
                parse_mode=ParseMode.MARKDOWN,
            )
        return video_path
    else:
        await app.bot.send_message(
            chat_id=config.TELEGRAM_CHAT_ID,
            text=(
                "❌ *Opal generation failed.*\n\n"
                "Check:\n"
                "• Session expired → run `python setup_opal.py` again\n"
                "• Opal UI changed → needs selector update\n"
                "• No Veo access on your Google account\n\n"
                f"Prompt was:\n`{veo_prompt}`"
            ),
            parse_mode=ParseMode.MARKDOWN,
        )
        return None
