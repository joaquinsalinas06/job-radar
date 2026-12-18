#!/usr/bin/env python3
"""Open the dedicated browser so you can log in once. Close the window when done.

Usage: python scripts/browser_login.py [url ...]
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from services.browser.session import browser_context

_PAGES = [
    "https://www.linkedin.com/login",
    "https://jooble.org/api/about",
    "https://www.reddit.com/prefs/apps",
]


async def main() -> None:
    async with browser_context() as context:
        for i, url in enumerate(sys.argv[1:] or _PAGES):
            page = context.pages[0] if i == 0 and context.pages else await context.new_page()
            try:
                await page.goto(url, timeout=60_000)
            except Exception as exc:
                print(f"Could not load {url}: {exc}")
        print("Browser open. Log in, then close the window.", flush=True)
        closed = asyncio.Event()
        context.on("close", lambda _: closed.set())
        await closed.wait()
    print("Session saved.")


if __name__ == "__main__":
    asyncio.run(main())
