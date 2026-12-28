"""Capture crisp Playwright screenshots of LeaseGuard (Upload, PDF Red-Flag Review, History)."""

from __future__ import annotations

import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "docs" / "screenshots"
BASE_URL = "http://127.0.0.1:8080"


async def capture_all() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []

    async with async_playwright() as p:
        exe = (
            Path.home()
            / "Library/Caches/ms-playwright/chromium-1260/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
        )
        kwargs = {"headless": True}
        if exe.exists():
            kwargs["executable_path"] = str(exe)

        browser = await p.chromium.launch(**kwargs)
        ctx = await browser.new_context(viewport={"width": 1440, "height": 960}, device_scale_factor=2, color_scheme="dark")
        page = await ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))

        # 1. Upload & Sample Contracts Landing
        await page.goto(BASE_URL, wait_until="networkidle")
        await page.wait_for_selector(".sample-card", timeout=10000)
        await page.wait_for_timeout(500)
        await page.screenshot(path=str(OUT_DIR / "01-upload.png"), full_page=True)
        print("Saved 01-upload.png")

        # 2. Click Apartment Lease sample (runs live Gemini or fallback + PyMuPDF bbox extraction!)
        await page.locator(".sample-card").first.click()
        await page.wait_for_selector(".bbox-overlay", timeout=45000)
        await page.wait_for_timeout(1200)
        await page.screenshot(path=str(OUT_DIR / "02-lease-review.png"), full_page=False)
        print("Saved 02-lease-review.png")

        # 3. Also review SWE Offer Letter for History richness
        await page.get_by_role("button", name="Upload").click()
        await page.wait_for_selector(".sample-card", timeout=10000)
        await page.locator(".sample-card").nth(1).click()
        await page.wait_for_selector(".bbox-overlay", timeout=45000)
        await page.wait_for_timeout(1200)
        await page.screenshot(path=str(OUT_DIR / "03-offer-review.png"), full_page=False)
        print("Saved 03-offer-review.png")

        # 4. History view
        await page.get_by_role("button", name="History").click()
        await page.wait_for_selector("table", timeout=10000)
        await page.wait_for_timeout(400)
        await page.screenshot(path=str(OUT_DIR / "04-history.png"), full_page=True)
        print("Saved 04-history.png")

        # 5. Architecture blueprint HTML
        await page.goto((ROOT / "docs" / "architecture.html").as_uri(), wait_until="networkidle")
        await page.wait_for_timeout(400)
        await page.screenshot(path=str(OUT_DIR / "05-architecture.png"), full_page=False)
        print("Saved 05-architecture.png")

        await browser.close()

    if errors:
        print("Page errors:", errors)
    else:
        print("Zero page errors!")


if __name__ == "__main__":
    asyncio.run(capture_all())
