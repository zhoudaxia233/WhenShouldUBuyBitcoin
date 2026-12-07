/**
 * Tests for the homepage layout: Today view first, section navigation,
 * and light/dark themes.
 */

import { describe, it, expect, beforeAll } from "vitest";
import { readFileSync } from "fs";
import { join } from "path";
import { Window } from "happy-dom";

describe("Site layout", () => {
    let html;
    let css;

    beforeAll(() => {
        html = readFileSync(join(process.cwd(), "docs", "index.html"), "utf-8");
        css = html.slice(html.indexOf("<style>"), html.indexOf("</style>"));
    });

    describe("navigation", () => {
        it("has one section button per view, Today first and active", () => {
            const tabs = [...html.matchAll(/<button class="main-tab[^"]*" type="button" data-tab="([a-z]+)"/g)].map(m => m[1]);
            expect(tabs).toEqual(["today", "charts", "backtest", "resources"]);
            expect(html).toMatch(/class="main-tab active" type="button" data-tab="today" aria-current="page"/);
        });

        it("has a panel for every view", () => {
            for (const tab of ["today", "charts", "backtest", "resources"]) {
                expect(html).toContain(`id="${tab}-tab"`);
            }
            expect(html).not.toContain('id="forecast-tab"');
            expect(html).not.toContain('id="analysis-tab"');
            expect(html).not.toContain('id="tools-tab"');
        });

        describe("phone tab bar", () => {
            const phoneNavRule = () => {
                const match = css.match(/\/\* Sections move to a bottom tab bar on phones \*\/\s*\.site-nav\s*\{([^}]*)\}/);
                expect(match).not.toBeNull();
                return match[1];
            };

            it("has one column per section button, so no slot sits empty", () => {
                const tabCount = [...html.matchAll(/<button class="main-tab[^"]*" type="button" data-tab=/g)].length;
                const columns = phoneNavRule().match(/grid-template-columns:\s*repeat\((\d+),/);
                expect(columns).not.toBeNull();
                expect(Number(columns[1])).toBe(tabCount);
            });

            it("is docked full width to the bottom edge, clear of the home indicator", () => {
                const rule = phoneNavRule();
                expect(rule).toMatch(/left:\s*0;/);
                expect(rule).toMatch(/right:\s*0;/);
                expect(rule).toMatch(/bottom:\s*0;/);
                expect(rule).toMatch(/padding-bottom:[^;]*env\(safe-area-inset-bottom/);
                expect(rule).toMatch(/border-top:\s*1px solid var\(--line\)/);
                // Overrides the pill shape the desktop nav uses
                expect(rule).toMatch(/border-radius:\s*0;/);
            });
        });

        it("opens the view named in the address", () => {
            expect(html).toContain("const linkedTab = location.hash.slice(1);");
            expect(html).toContain("history.replaceState");
        });

        it("loads charts only when the charts view opens", () => {
            const init = html.slice(html.indexOf("document.addEventListener('DOMContentLoaded', () => {\n            document.getElementById('todayDate')"));
            expect(init.slice(0, 600)).not.toContain("setActiveChart(");
            expect(html).toContain("if (tabName === 'charts') {");
        });
    });

    describe("Today view", () => {
        it("keeps the full-screen viewer outside every view, so Today links can open it", () => {
            // Regression: the viewer sat inside the Charts panel, which is
            // display:none on Today, so chart links there opened nothing visible
            const doc = new Window().document;
            doc.write(html);
            for (const id of ["chartFullscreen", "chartFullscreenFrame", "chartFullscreenTitle", "chartFullscreenClose"]) {
                const el = doc.getElementById(id);
                expect(el, id).not.toBeNull();
                expect(el.closest(".tab-content"), id).toBeNull();
            }
        });

        it("answers without a button press", () => {
            expect(html).not.toContain('id="checkButton"');
            expect(html).toContain('id="todayHeadline"');
            expect(html).toContain('id="todayActions"');
            expect(html).toContain('id="todayRefresh"');
        });

        it("shows the readings against past cycle bottoms next to the ahr999 meter", () => {
            for (const id of ["todayCycle", "todayCycleRows", "todayCycleChip", "todayCycleHistory", "todayMeter", "todayNeedle", "todayAhr999"]) {
                expect(html).toContain(`id="${id}"`);
            }
            expect(html).toContain("ahr999 · how much extra");
        });

        it("no longer gives the power-law trend a card of its own", () => {
            for (const id of ["todayTrend", "todayTrendBar", "todayDcaCost", "todayDcaBar", "todayCrossSection"]) {
                expect(html).not.toContain(`id="${id}"`);
            }
            expect(html).not.toContain(">Power-law trend<");
        });

        it("keeps the full daily summary and the detailed numbers behind disclosures", () => {
            expect(html).toMatch(/<details class="card disclosure">\s*<summary>Full daily summary/);
            expect(html).toMatch(/<summary>Detailed valuation numbers<\/summary>\s*<div id="results"/);
        });

        it("loads the Today view script before the real-time checker", () => {
            expect(html.indexOf('<script src="today.js"></script>')).toBeGreaterThan(-1);
            expect(html.indexOf('<script src="today.js"></script>')).toBeLessThan(html.indexOf('<script src="realtime.js"></script>'));
        });
    });

    describe("themes", () => {
        it("defines every colour token for light and both dark paths", () => {
            const light = css.match(/:root \{([\s\S]*?)\n        \}/)[1];
            const tokens = [...light.matchAll(/(--[a-z0-9-]+):/g)].map(m => m[1]).filter(t => !t.startsWith("--font") && t !== "--shadow");
            const mediaDark = css.slice(css.indexOf('@media (prefers-color-scheme: dark) {\n            :root:not([data-theme="light"]) {'));
            const explicitDark = css.slice(css.indexOf(':root[data-theme="dark"] {'));
            for (const token of tokens) {
                expect(mediaDark.slice(0, 2500)).toContain(`${token}:`);
                expect(explicitDark.slice(0, 2500)).toContain(`${token}:`);
            }
        });

        it("paints the body from tokens", () => {
            expect(css).toMatch(/body \{\s*font-family: var\(--font-body\);\s*background: var\(--bg\);\s*color: var\(--ink\);/);
        });

        it("applies a saved theme before the page renders, tolerating blocked storage", () => {
            const head = html.slice(0, html.indexOf("<style>"));
            expect(head).toMatch(/try \{\s*const savedTheme = localStorage\.getItem\('theme'\);/);
        });

        it("has a labelled theme toggle", () => {
            expect(html).toMatch(/id="themeToggle" class="theme-toggle" type="button" aria-label="Switch to dark mode"/);
            expect(html).toContain("function toggleTheme()");
        });
    });
});

describe("Backtest findings", () => {
    let doc;

    beforeAll(() => {
        doc = new Window().document;
        doc.write(readFileSync(join(process.cwd(), "docs", "index.html"), "utf-8"));
    });

    it("leads the Backtest view, before the form", () => {
        const tab = doc.getElementById("backtest-tab");
        const findings = doc.getElementById("backtestFindings");
        expect(findings.closest("#backtest-tab")).toBe(tab);
        const form = tab.querySelector(".backtest-form");
        expect(findings.compareDocumentPosition(form) & 4).toBeTruthy(); // form follows
    });

    it("compares the strategies on the same money", () => {
        const rows = [...doc.querySelectorAll("#backtestFindings .finding-row")].map((row) => ({
            label: row.querySelector(".finding-label").textContent.trim(),
            value: row.querySelector(".finding-value").textContent.trim(),
        }));
        expect(rows.map((r) => r.value)).toEqual(["$533", "$556", "$460"]);
        expect(rows[0].label).toMatch(/Plain daily DCA/);
        expect(doc.getElementById("backtestFindings").textContent).toMatch(/only data known on each/);
    });

    it("repeats the result over rolling windows, not one period only", () => {
        const rows = [...doc.querySelectorAll("#backtestFindings .findings-window")].map((row) =>
            row.textContent.replace(/\s+/g, " ").trim()
        );
        expect(rows).toHaveLength(2);
        expect(rows[0]).toMatch(/10 of 11.*\+5\.7%.*−1\.3%.*\+10\.3%/);
        expect(rows[1]).toMatch(/5 of 11.*−2\.0%.*−14\.2%.*\+5\.1%/);
        expect(doc.getElementById("backtestFindings").textContent).toMatch(/windows overlap/i);
    });

    it("does not claim more than the rolling windows show", () => {
        const takeaway = doc.querySelector("#backtestFindings .findings-takeaway").textContent;
        expect(takeaway).not.toMatch(/it lost when/);
        const note = doc.querySelector("#today-tab .measure-card--meter .measure-note").textContent;
        expect(note).not.toMatch(/at best/);
    });

    it("offers to run your own backtest", () => {
        const run = doc.querySelector("#backtestFindings .findings-run");
        expect(run.getAttribute("href")).toBe("#backtestForm");
        expect(doc.getElementById("backtestForm")).not.toBeNull();
    });

    it("is not repeated as small print inside the form", () => {
        expect(doc.querySelector(".backtest-form .strategy-evidence")).toBeNull();
    });

    it("is what the ahr999 note on Today cites and links to", () => {
        const note = doc.querySelector("#today-tab .measure-card--meter .measure-note");
        expect(note.textContent).toMatch(/4%/);
        expect(note.textContent).toMatch(/14%/);
        const link = note.querySelector("button, a");
        expect(link.getAttribute("onclick")).toContain("switchMainTab('backtest')");
    });
});

describe("Cycle readings", () => {
    it("are built from the price history and the live price", () => {
        const realtime = readFileSync(join(process.cwd(), "docs", "realtime.js"), "utf-8");
        expect(realtime).toContain("window.TodayView.buildCycle(");
        expect(realtime).not.toContain("renderCrossChecks");
    });

    it("come with futures funding in the market backdrop", () => {
        const html = readFileSync(join(process.cwd(), "docs", "index.html"), "utf-8");
        expect(html).toContain("https://fapi.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT&limit=90");
        expect(html).toContain("these turned early in past bear markets");
    });
});

describe("Trend outlook", () => {
    let html;
    let doc;

    beforeAll(() => {
        html = readFileSync(join(process.cwd(), "docs", "index.html"), "utf-8");
        doc = new Window().document;
        doc.write(html);
    });

    it("sits in the Charts view below the core charts", () => {
        const block = doc.getElementById("trendOutlook");
        expect(block).not.toBeNull();
        expect(block.closest(".tab-content").id).toBe("charts-tab");
        const order = [...doc.querySelectorAll("#charts-tab .chart-container, #trendOutlook, #charts-tab .reference-charts")].map(el => el.id || el.className);
        expect(order).toEqual(["chart-container", "trendOutlook", "reference-charts"]);
        expect(doc.getElementById("trendOutlookBody")).not.toBeNull();
    });

    it("replaces the forecast page everywhere", () => {
        expect(html).not.toContain("switchMainTab('forecast')");
        expect(html).not.toContain("calculateForecast");
        expect(html).not.toContain('id="forecastDate"');
        expect(html).toContain('<script src="trend_outlook.js"></script>');
    });

    it("points the Today explore card at the outlook", () => {
        const card = [...doc.querySelectorAll(".explore-card")].find(el => el.textContent.includes("Where the trend points"));
        expect(card).toBeTruthy();
        expect(card.getAttribute("onclick")).toBe("showTrendOutlook()");
    });

    it("sends old forecast links to the outlook", () => {
        expect(html).toMatch(/linkedTab === 'forecast'\) \{\s*showTrendOutlook\(\);/);
    });
});
