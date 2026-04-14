"""
One-time setup for Google Opal browser session.

Run this once:
    python setup_opal.py

What it does:
  1. Opens a real browser window
  2. You log into your Google account
  3. You create your Opal video workflow (instructions below)
  4. You paste the workflow URL into the terminal
  5. Session + URL are saved — all future runs are headless/automatic
"""
import asyncio
import os
import sys

SESSION_DIR = os.path.join(os.path.dirname(__file__), "data", "browser_session")
OPAL_URL_FILE = os.path.join(os.path.dirname(__file__), "data", "opal_workflow_url.txt")
os.makedirs(os.path.dirname(OPAL_URL_FILE), exist_ok=True)


async def main():
    from playwright.async_api import async_playwright

    print("\n" + "="*60)
    print("  GOOGLE OPAL — ONE-TIME SETUP")
    print("="*60)

    async with async_playwright() as p:
        browser = await p.chromium.launch_persistent_context(
            SESSION_DIR,
            headless=False,
            viewport={"width": 1280, "height": 900},
        )
        page = await browser.new_page()

        # Step 1: Log in
        print("\nStep 1: Logging into Google...")
        await page.goto("https://accounts.google.com")
        print("\n  Log into your Google account in the browser window.")
        print("  Once you're fully logged in, come back here.\n")
        input("  Press ENTER when logged in > ")

        # Step 2: Create Opal workflow
        print("\nStep 2: Creating your Opal video workflow...")
        await page.goto("https://opal.google/")
        await page.wait_for_timeout(2000)
        print("""
  In the browser:
  ─────────────────────────────────────────────────────
  1. Click "Create new" or "New App"
  2. In the description box, paste this EXACTLY:

     "Take a short text prompt from the user and generate
      a vertical 9:16 short-form video using Veo.
      The video should be 15-30 seconds, cinematic quality,
      suitable for TikTok and Instagram Reels."

  3. Let Opal build the workflow (takes ~30 seconds)
  4. When the workflow is ready, click "Save" or "Publish"
  5. Copy the URL from your browser address bar
  ─────────────────────────────────────────────────────
        """)
        input("  Press ENTER when your workflow is ready and saved > ")

        current_url = page.url
        print(f"\n  Current browser URL: {current_url}")
        print("\n  Paste your Opal workflow URL below.")
        print("  (It should look like: https://opal.google/app/... or similar)")
        print("  Press ENTER with no input to use the current browser URL.\n")

        user_url = input("  Workflow URL (or ENTER to use current): ").strip()
        workflow_url = user_url if user_url else current_url

        # Save the URL
        with open(OPAL_URL_FILE, "w", encoding="utf-8") as f:
            f.write(workflow_url)

        print(f"\n  Saved workflow URL: {workflow_url}")

        await browser.close()

    print("\n" + "="*60)
    print("  Setup complete!")
    print("="*60)
    print("\nYour Opal session and workflow are saved.")
    print("When you approve a video idea on Telegram, the bot will")
    print("automatically open this workflow, enter the prompt, and")
    print("download the generated video.\n")


if __name__ == "__main__":
    asyncio.run(main())
