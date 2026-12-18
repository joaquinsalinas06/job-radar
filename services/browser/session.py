"""One dedicated browser profile for logged-in sites. The user logs in by hand once;
cookies stay in data/browser-profile (gitignored). No password ever passes through code."""
import asyncio
import shutil
import time
from dataclasses import dataclass
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator, Callable

import structlog
from playwright.async_api import BrowserContext, Page, async_playwright

logger = structlog.get_logger(__name__)

PROFILE_DIR = Path(__file__).parent.parent.parent / "data" / "browser-profile"


_turn: tuple[object, asyncio.Lock] | None = None


def _lock() -> asyncio.Lock:
    """One user of the profile at a time inside this process (Chrome enforces it across processes)."""
    global _turn
    loop = asyncio.get_running_loop()
    if _turn is None or _turn[0] is not loop:
        _turn = (loop, asyncio.Lock())
    return _turn[1]


@dataclass
class Attention:
    """Something only the person can do. `message` is None once it is no longer needed."""
    message: str | None


needs_you = Attention(None)


async def _notify(message: str) -> None:
    if shutil.which("osascript"):  # message is passed as an argument, never inside the script
        process = await asyncio.create_subprocess_exec(
            "osascript", "-e", "on run argv", "-e",
            'display notification (item 1 of argv) with title "Job Radar" sound name "Ping"', "-e", "end run", message)
        await process.wait()


async def wait_for_human(context: BrowserContext, page: Page, still_blocked: Callable, message: str,
                         timeout: float = 600.0) -> bool:
    """Show the window, tell the user, and wait while they solve it themselves. True when solved."""
    logger.warning("browser.needs_you", message=message)
    needs_you.message = message
    try:
        await _notify(message)
        await _window(context, page, "normal")
        await page.bring_to_front()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            await page.wait_for_timeout(2_000)
            if not await still_blocked(page):
                await minimize(context, page)
                return True
        return False
    finally:
        needs_you.message = None


async def minimize(context: BrowserContext, page: Page) -> None:
    await _window(context, page, "minimized")


async def _window(context: BrowserContext, page: Page, state: str) -> None:
    try:
        cdp = await context.new_cdp_session(page)
        window = await cdp.send("Browser.getWindowForTarget")
        await cdp.send("Browser.setWindowBounds", {"windowId": window["windowId"], "bounds": {"windowState": state}})
    except Exception as exc:
        logger.warning("browser.window_failed", error=str(exc)[:200])


@asynccontextmanager
async def browser_context(headless: bool = False) -> AsyncIterator[BrowserContext]:
    async with _lock(), _open(headless) as context:
        yield context


@asynccontextmanager
async def _open(headless: bool) -> AsyncIterator[BrowserContext]:
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as pw:
        kwargs = dict(user_data_dir=str(PROFILE_DIR), headless=headless, no_viewport=True)
        try:
            context = await pw.chromium.launch_persistent_context(channel="chrome", **kwargs)
        except Exception as exc:
            logger.warning("browser.chrome_unavailable_using_chromium", error=str(exc)[:200])
            context = await pw.chromium.launch_persistent_context(**kwargs)
        try:
            yield context
        finally:
            await context.close()
