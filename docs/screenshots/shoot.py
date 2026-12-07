"""Console screenshots: full page at 1320 px, then each section. Needs `npx vite preview --port 4319` running."""
import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

OUT = Path(__file__).parent
SECTIONS = {"desk.png": ".x", "scoreboard.png": "#score-h", "ablations.png": "#abl-h", "gate.png": "#gate-h",
            "claims.png": "#claims-h"}


async def main(url: str = "http://localhost:4319/") -> None:
    async with async_playwright() as p:
        b = await p.chromium.launch(channel="chrome") if "--chrome" in sys.argv else await p.chromium.launch()
        page = await b.new_page(viewport={"width": 1320, "height": 900}, device_scale_factor=1)
        await page.goto(url)
        await page.wait_for_selector("#score-h")
        await page.wait_for_timeout(1200)
        await page.screenshot(path=OUT / "overview.png", full_page=True)
        for name, sel in SECTIONS.items():
            if name == "desk.png":
                await page.locator("#desk-h").locator("xpath=..").screenshot(path=OUT / name)
                continue
            await page.locator(sel).locator("xpath=ancestor::section[1]").screenshot(path=OUT / name)
        await b.close()


if __name__ == "__main__":
    asyncio.run(main())
