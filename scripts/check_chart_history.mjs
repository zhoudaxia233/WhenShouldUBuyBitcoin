// Run with node scripts/check_chart_history.mjs. A DOM mock cannot traverse iframe history.
import assert from "node:assert/strict";
import { chromium } from "playwright";

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH });
try {
    for (const width of [1340, 390]) {
        const page = await browser.newPage({ viewport: { width, height: 844 }, hasTouch: width === 390 });
        page.setDefaultTimeout(4000);
        await page.route("**/*", route => {
            const { hostname, pathname } = new URL(route.request().url());
            if (hostname !== "test.local") return route.abort();
            if (pathname === "/") return route.fulfill({ path: "docs/index.html" });
            if (pathname === "/today.js") return route.fulfill({ path: "docs/today.js" });
            if (pathname.startsWith("/charts/")) {
                return route.fulfill({ contentType: "text/html", body: `
                    <script>
                        const frame = window.frameElement;
                        if (frame.id === "chartFullscreenFrame") {
                            frame.dataset.initialVisibility = getComputedStyle(frame).visibility;
                        }
                    </script>
                    <p>Chart loaded</p>` });
            }
            return route.abort();
        });
        await page.goto("http://test.local/");
        await page.evaluate(() => window.TodayView.renderBackdrop({ sections: [
            { chart: "MA Cross Analysis", metrics: { regime: "bearish" } },
            { chart: "On-Chain Bottom Signals", metrics: { mvrv: 0.83, data_date: "2026-12-05" } },
            { chart: "Net Liquidity", metrics: { net_liquidity_90d_delta: -101 } },
            { chart: "Macro Canary", metrics: { environment: "Dual tightening" } },
        ] }));
        for (const name of ["Net liquidity", "Moving averages", "MVRV", "Macro Canary"]) {
            const card = page.locator("#todayBackdrop button").filter({ hasText: name });
            if (name === "Moving averages" || name === "MVRV") {
                await card.click();
                await page.frameLocator("#chartFullscreenFrame").getByText("Chart loaded").waitFor();
                if (name === "MVRV") await page.keyboard.press("Escape");
                else await page.click("#chartFullscreenClose");
                await page.waitForFunction(() => !history.state?.chartFullscreen);
            }
            await card.click();
            await page.frameLocator("#chartFullscreenFrame").getByText("Chart loaded").waitFor();
            const frame = page.locator("#chartFullscreenFrame");
            assert.equal(await frame.getAttribute("data-initial-visibility"), "hidden");
            assert(await frame.isVisible());
            await page.goBack();
            await page.locator("#chartFullscreen").waitFor({ state: "hidden" });
            assert(await card.evaluate(el => document.activeElement === el &&
                !document.body.classList.contains("chart-fullscreen-open")));
            console.log(width, name, "Back restored the card");
        }
        await page.close();
    }
} finally {
    await browser.close();
}
