/**
 * Tests for the Today view: verdict, action rows, meter and market backdrop.
 */

import { describe, it, expect } from "vitest";
import { readFileSync } from "fs";
import { join } from "path";

// today.js is a classic browser script; evaluate it with a CommonJS-style
// module object so it exports its helpers instead of touching the DOM.
function loadToday() {
    const source = readFileSync(join(process.cwd(), "docs", "today.js"), "utf-8");
    const module = { exports: {} };
    new Function("module", source)(module);
    return module.exports;
}

const today = loadToday();

function status(overrides = {}) {
    return {
        price: 86550.68,
        dcaCost: 70566.24,
        ratioDCA: 1.227,
        dcaDistance: { inZone: false, percentage: 18.5 },
        trendValue: 142849.86,
        ratioTrend: 0.606,
        trendDistance: { inZone: true, percentage: 39.4 },
        isDoubleUndervalued: false,
        ahr999: 0.743,
        ahr999Zone: { zone: "dca" },
        ahr999Percentile: 33.0,
        cycle: { count: 2, total: 6 },
        ...overrides,
    };
}

const onchain = { score: 77.2, zone: "Undervalued", date: "2026-09-30" };
const TODAY = new Date("2026-10-02T10:00:00Z");

describe("buildVerdict", () => {
    it("keeps regular buying and says the buy zone is not reached", () => {
        const verdict = today.buildVerdict(status(), onchain, TODAY);
        expect(verdict.headline).toBe("Keep buying steadily. Not in the buy zone yet.");
        expect(verdict.actions.map(a => a.title)).toEqual([
            "Regular DCA: keep going",
            "Extra buy: not yet",
            "On-chain signals: undervalued (77/100)",
        ]);
        expect(verdict.actions[1].detail).toBe("2 of 6 readings at past cycle-bottom levels · 4 needed");
        expect(verdict.actions[1].tone).toBe("warn");
    });

    it("calls the buy zone when at least 4 of the 6 readings are at past cycle-bottom levels", () => {
        const verdict = today.buildVerdict(status({ cycle: { count: 4, total: 6 } }), onchain, TODAY);
        expect(verdict.headline).toBe("In the buy zone. A good time to add extra.");
        expect(verdict.actions[1].title).toBe("Extra buy: yes");
        expect(verdict.actions[1].detail).toBe("4 of 6 readings at past cycle-bottom levels");
        expect(verdict.actions[1].tone).toBe("good");
    });

    it("does not let ahr999 or the power-law trend alone change the verdict", () => {
        // The power law is downplayed: being below it no longer calls the buy zone
        const below = today.buildVerdict(status({ isDoubleUndervalued: true, ahr999: 0.4, ahr999Zone: { zone: "bottom" } }), onchain, TODAY);
        const watch = today.buildVerdict(status({ ahr999: 1.5, ahr999Zone: { zone: "watch" } }), onchain, TODAY);
        for (const verdict of [below, watch]) {
            expect(verdict.headline).toBe("Keep buying steadily. Not in the buy zone yet.");
            expect(verdict.actions[0].title).toBe("Regular DCA: keep going");
            expect(verdict.actions[1].title).toBe("Extra buy: not yet");
        }
    });

    it("counts only the readings it could compute", () => {
        const verdict = today.buildVerdict(status({ cycle: { count: 4, total: 5 } }), onchain, TODAY);
        expect(verdict.actions[1].detail).toBe("4 of 5 readings at past cycle-bottom levels");
    });

    it("explains why regular buying continues and links to the backtest", () => {
        const first = today.buildVerdict(status(), onchain, TODAY).actions[0];
        // The row leaves the Today view, so it says where it goes
        expect(first.detail).toBe("Signals barely beat it in our backtest · See results");
        expect(first.target).toEqual({ tab: "backtest", title: "Backtest" });
    });

    it("says when on-chain signals are not cheap yet", () => {
        const verdict = today.buildVerdict(status(), { score: 45, zone: "Watch", date: "2026-09-30" }, TODAY);
        expect(verdict.actions[2].title).toBe("On-chain signals: not cheap yet (45/100)");
        expect(verdict.actions[2].tone).toBe("warn");
    });

    it("flags an old on-chain reading instead of presenting it as current", () => {
        const verdict = today.buildVerdict(status(), { score: 77.2, zone: "Undervalued", date: "2026-07-02" }, TODAY);
        expect(verdict.actions[2].tone).toBe("stale");
        expect(verdict.actions[2].detail).toBe("Last reading Jul 2, 92 days old");
    });

    it("links every action to the chart, page or panel behind it", () => {
        const targets = today.buildVerdict(status(), onchain, TODAY).actions.map(a => a.target);
        expect(targets).toEqual([
            { tab: "backtest", title: "Backtest" },
            { anchor: "todayCycle", title: "Versus past cycle bottoms" },
            // The date busts a cached copy of the self-contained detail page
            { src: "charts/bottom_signals.html?v=2026-09-30", title: "On-chain bottom signals" },
        ]);
    });

    it("omits the on-chain row when there is no on-chain data", () => {
        expect(today.buildVerdict(status(), null, TODAY).actions).toHaveLength(2);
    });

    it("explains and dates a current on-chain reading", () => {
        expect(today.buildVerdict(status(), onchain, TODAY).actions[2].detail).toBe("Sentiment gauge, not a buy signal · Sep 30");
    });
});

describe("cheapness and meter", () => {
    it("turns the ahr999 percentile into share of cheaper-than days", () => {
        expect(today.cheaperThanShare(33.0)).toBe(67);
        expect(today.cheaperThanShare(0)).toBe(100);
        expect(today.cheaperThanShare(100)).toBe(0);
    });

    it("points the needle left for expensive and right for cheap", () => {
        const left = today.needlePoint(0);
        const right = today.needlePoint(100);
        const middle = today.needlePoint(50);
        expect(left.x).toBeCloseTo(70, 5);
        expect(left.y).toBeCloseTo(200, 5);
        expect(right.x).toBeCloseTo(330, 5);
        expect(middle.x).toBeCloseTo(200, 5);
        expect(middle.y).toBeCloseTo(70, 5);
    });

    it("clamps the needle to the dial", () => {
        expect(today.needlePoint(140)).toEqual(today.needlePoint(100));
        expect(today.needlePoint(-5)).toEqual(today.needlePoint(0));
    });
});

describe("buildBackdrop", () => {
    const report = {
        sections: [
            { chart: "MA Cross Analysis", metrics: { regime: "bullish", last_golden_cross: "2026-09-08", last_death_cross: "2025-11-16" } },
            { chart: "Supplemental Bottoming Signals", metrics: { fear_greed_value: 74, fear_greed_classification: "Greed" } },
            { chart: "Net Liquidity", metrics: { net_liquidity_90d_delta: -60.5 } },
            { chart: "Funding & Credit Stress", metrics: { stress_flags: 0 } },
            { chart: "On-Chain Bottom Signals", metrics: { composite_score: 77.2, zone: "Undervalued", data_date: "2026-07-02" } },
        ],
    };

    it("summarises the four backdrop signals", () => {
        expect(today.buildBackdrop(report)).toEqual([
            { label: "Moving averages", value: "Bullish", detail: "Golden cross Sep 8", target: { src: "charts/ma_cross_analysis.html", title: "MA Cross Analysis" } },
            { label: "Fear & Greed", value: "74 · Greed", detail: "Crowd sentiment index", target: null },
            { label: "Net liquidity", value: "Falling", detail: "−61 bn in 90 days", target: { src: "charts/net_liquidity.html", title: "Net Liquidity" } },
            { label: "Funding & credit", value: "Calm", detail: "0 of 3 stress signs", target: { src: "charts/funding_credit_stress.html", title: "Funding & Credit Stress" } },
        ]);
    });

    it("skips signals the report does not have", () => {
        expect(today.buildBackdrop({ sections: [report.sections[3]] })).toEqual([
            { label: "Funding & credit", value: "Calm", detail: "0 of 3 stress signs", target: { src: "charts/funding_credit_stress.html", title: "Funding & Credit Stress" } },
        ]);
        expect(today.buildBackdrop(null)).toEqual([]);
    });

    it("describes rising liquidity and stress", () => {
        const cards = today.buildBackdrop({
            sections: [
                { chart: "MA Cross Analysis", metrics: { regime: "bearish", last_golden_cross: "2026-01-02", last_death_cross: "2026-05-04" } },
                { chart: "Net Liquidity", metrics: { net_liquidity_90d_delta: 120.4 } },
                { chart: "Funding & Credit Stress", metrics: { stress_flags: 2 } },
            ],
        });
        expect(cards).toEqual([
            { label: "Moving averages", value: "Bearish", detail: "Death cross May 4", target: { src: "charts/ma_cross_analysis.html", title: "MA Cross Analysis" } },
            { label: "Net liquidity", value: "Rising", detail: "+120 bn in 90 days", target: { src: "charts/net_liquidity.html", title: "Net Liquidity" } },
            { label: "Funding & credit", value: "Stressed", detail: "2 of 3 stress signs", target: { src: "charts/funding_credit_stress.html", title: "Funding & Credit Stress" } },
        ]);
    });

    it("adds MVRV and futures funding as context, next to sentiment", () => {
        const withMvrv = {
            sections: [
                ...report.sections.slice(0, 4),
                { chart: "On-Chain Bottom Signals", metrics: { composite_score: 77.2, zone: "Undervalued", mvrv: 1.1349, data_date: "2026-09-30" } },
            ],
        };
        expect(today.buildBackdrop(withMvrv, 5.2, TODAY).map(c => [c.label, c.value, c.detail])).toEqual([
            ["Moving averages", "Bullish", "Golden cross Sep 8"],
            ["Fear & Greed", "74 · Greed", "Crowd sentiment index"],
            ["MVRV", "1.13", "On-chain · Sep 30"],
            ["Futures funding", "+5% a year", "30-day average · longs paying"],
            ["Net liquidity", "Falling", "−61 bn in 90 days"],
            ["Funding & credit", "Calm", "0 of 3 stress signs"],
        ]);
        const mvrv = today.buildBackdrop(withMvrv, null, TODAY).find(c => c.label === "MVRV");
        expect(mvrv.target).toEqual({ src: "charts/bottom_signals.html?v=2026-09-30", title: "On-chain bottom signals" });
    });

    it("says who pays when funding turns negative", () => {
        const card = today.buildBackdrop({ sections: [] }, -3.4, TODAY)[0];
        expect(card).toEqual({ label: "Futures funding", value: "−3% a year", detail: "30-day average · shorts paying", target: null });
    });

    it("flags an old MVRV reading", () => {
        const old = { sections: [{ chart: "On-Chain Bottom Signals", metrics: { composite_score: 70, zone: "Undervalued", mvrv: 1.17, data_date: "2026-07-02" } }] };
        expect(today.buildBackdrop(old, null, TODAY)[0].detail).toBe("Last reading Jul 2, 92 days old");
    });

    it("reads the on-chain reading from the report", () => {
        expect(today.onchainFromReport(report)).toEqual({ score: 77.2, zone: "Undervalued", date: "2026-07-02" });
        expect(today.onchainFromReport({ sections: [] })).toBeNull();
    });
});

// Daily closes ending the day before `now`, oldest first
function dailyHistory(closes, lastDate) {
    const last = Date.parse(lastDate + "T00:00:00Z");
    return closes.map((close, i) => ({
        date: new Date(last - (closes.length - 1 - i) * 86400000).toISOString().slice(0, 10),
        close,
    }));
}

describe("weeklyCloses", () => {
    it("ends each week on Sunday and closes the current week with the live price", () => {
        const history = [
            { date: "2026-11-29", close: 1 }, // Sunday
            { date: "2026-11-30", close: 2 }, // Monday: a new week
            { date: "2026-12-05", close: 3 },
            { date: "2026-12-06", close: 4 }, // Sunday
            { date: "2026-12-07", close: 4.5 }, // today's partial row: the live price replaces it
        ];
        expect(today.weeklyCloses(history, 5, new Date("2026-12-07T10:00:00Z"))).toEqual([1, 4, 5]);
    });
});

describe("buildCycle", () => {
    // A peak of 250 long ago, then 100 every day; the live price is 60
    const NOW = new Date("2026-12-07T10:00:00Z");
    const history = dailyHistory([250, ...new Array(1499).fill(100)], "2026-12-06");
    const input = { history, price: 60, now: NOW, ratioDCA: 0.69, dcaCost: 69256, ahr999: 0.23 };

    it("reads the six price-only measures against past cycle bottoms", () => {
        const cycle = today.buildCycle(input);
        expect(cycle.rows.map(r => [r.key, r.text])).toEqual([
            ["ma200w", "0.60×"],
            ["ma2y", "0.60×"],
            ["dca", "0.69×"],
            ["ahr999", "0.23"],
            ["rsiw", "0.0"],
            ["drawdown", "−76%"],
        ]);
        expect(cycle.rows.map(r => r.note)).toEqual([
            "Average $100",
            "Average $100",
            "Cost $69,256",
            "Includes the power-law trend",
            "Lower than at any past bottom",
            "Day 1500 · past bear-market bottoms came on day 363–410",
        ]);
        expect(cycle.count).toBe(6);
        expect(cycle.total).toBe(6);
        expect(cycle.rows.every(r => r.atBottom)).toBe(true);
    });

    it("shows where each past bottom read, oldest first", () => {
        const row = today.buildCycle(input).rows[0];
        expect(row.label).toBe("Price ÷ 200-week average");
        expect(row.bottoms).toEqual([
            { year: "2015", value: 0.92 },
            { year: "2018", value: 1.02 },
            { year: "2020", value: 0.9 },
            { year: "2022", value: 0.66 },
        ]);
        expect(row.threshold).toBe(1);
    });

    it("counts none when price is far above past bottom levels", () => {
        const cycle = today.buildCycle({ ...input, price: 150, ratioDCA: 1.3, dcaCost: 115000, ahr999: 1.1 });
        expect(cycle.count).toBe(0);
        expect(cycle.rows.find(r => r.key === "rsiw").note).toBe("Past bottoms 30–46");
        expect(cycle.rows.find(r => r.key === "drawdown").text).toBe("−40%");
    });

    it("dates a new high as day 0", () => {
        const cycle = today.buildCycle({ ...input, price: 300 });
        expect(cycle.rows.find(r => r.key === "drawdown").text).toBe("0%");
        expect(cycle.rows.find(r => r.key === "drawdown").note).toBe("At a new high");
    });

    it("leaves out a reading it cannot compute", () => {
        const short = dailyHistory(new Array(800).fill(100), "2026-12-06");
        const cycle = today.buildCycle({ ...input, history: short });
        expect(cycle.rows.map(r => r.key)).not.toContain("ma200w");
        expect(cycle.total).toBe(5);
    });

    it("attaches what followed past days with the same count", () => {
        expect(today.buildCycle(input).history).toEqual({
            title: "After past days at 6 of 6",
            sub: "112 days · 2015, 2020, 2022",
            stats: [
                { label: "Higher 1 year later", value: "112 / 112", detail: "" },
                { label: "1-year gain", value: "+42%", detail: "median · lowest +13%" },
                { label: "Fell further first", value: "−19%", detail: "median · worst −30%" },
            ],
        });
        const none = today.buildCycle({ ...input, price: 150, ratioDCA: 1.3, dcaCost: 115000, ahr999: 1.1 }).history;
        expect(none.title).toBe("After past days at 0 of 6");
        expect(none.sub).toBe("2,691 days · 2014–2025");
        expect(none.stats[0].value).toBe("1,566 / 2,691");
        expect(none.stats[1]).toEqual({ label: "1-year gain", value: "+36%", detail: "median · lowest −83%" });
    });
});

describe("annualFunding", () => {
    it("annualises the average 8-hour funding rate", () => {
        const rates = new Array(90).fill({ fundingRate: "0.0000456621" });
        expect(Math.round(today.annualFunding(rates))).toBe(5);
        expect(today.annualFunding([])).toBeNull();
        expect(today.annualFunding(null)).toBeNull();
    });
});

describe("Today rendering", () => {
    async function openToday() {
        const { Window } = await import("happy-dom");
        const window = new Window();
        window.document.body.innerHTML = '<div id="today-tab"><h1 id="todayHeadline"></h1><ul id="todayActions"></ul>'
            + '<section id="todayCycle"><span id="todayCycleChip"></span><div id="todayCycleRows"></div></section>'
            + '<div id="todayCycleHistory"></div></div>';
        const source = readFileSync(join(process.cwd(), "docs", "today.js"), "utf-8");
        new Function("window", "document", "self", source)(window, window.document, window);
        return window;
    }

    it("shows guidance as a separate accessible line only when available", async () => {
        const { document, TodayView } = await openToday();
        document.body.innerHTML = '<div id="todayBackdrop"></div>';
        const metrics = {outlook:"Strong headwind for BTC", explanation:"Rates rose.", guidance:"Avoid leverage."};
        const report = {sections:[{chart:"Macro Canary", metrics}]};
        TodayView.renderBackdrop(report);
        const card = document.querySelector("#todayBackdrop button");
        expect(card.querySelector(".backdrop-guidance").textContent).toBe(metrics.guidance);
        expect(card.getAttribute("aria-label")).toContain(metrics.guidance);
        metrics.guidance = null;
        TodayView.renderBackdrop(report);
        expect(document.querySelector(".backdrop-guidance")).toBeNull();
    });

    // Regression: the second and third rows opened a viewer hidden inside
    // the Charts panel. Each row must reach its own destination.
    it("sends the DCA row to the backtest, extra buy to the cycle panel, on-chain to its chart", async () => {
        const window = await openToday();
        const calls = [];
        window.switchMainTab = (tab) => calls.push(["tab", tab]);
        window.openChartFullscreen = (src, title) => calls.push(["chart", src, title]);
        window.document.getElementById("todayCycle").scrollIntoView = () => calls.push(["scroll", "todayCycle"]);
        const history = dailyHistory(new Array(1500).fill(100), "2026-12-06");
        const cycle = window.TodayView.buildCycle({ history, price: 90, now: new Date("2026-12-07T10:00:00Z"), ratioDCA: 0.95, dcaCost: 95, ahr999: 0.7 });
        window.TodayView.renderStatus(status({ cycle }), { ...onchain, date: "2026-09-30" });

        const rows = window.document.querySelectorAll("#todayActions .today-action");
        expect(rows.length).toBe(3);
        rows.forEach((row) => row.click());
        expect(calls).toEqual([
            ["tab", "backtest"],
            ["scroll", "todayCycle"],
            ["chart", "charts/bottom_signals.html?v=2026-09-30", "On-chain bottom signals"],
        ]);
    });

    it("draws each reading on its track with past bottoms and the history card", async () => {
        const window = await openToday();
        const history = dailyHistory([250, ...new Array(1499).fill(100)], "2026-12-06");
        const cycle = window.TodayView.buildCycle({ history, price: 60, now: new Date("2026-12-07T10:00:00Z"), ratioDCA: 0.69, dcaCost: 69256, ahr999: 0.23 });
        window.TodayView.renderStatus(status({ cycle }), onchain);

        const doc = window.document;
        const rows = doc.querySelectorAll("#todayCycleRows .cy-row");
        expect(rows.length).toBe(6);
        expect(rows[0].querySelector(".cy-label").textContent).toBe("Price ÷ 200-week average");
        expect(rows[0].querySelector(".cy-value").textContent).toBe("0.60×");
        expect(rows[0].querySelectorAll(".cy-dot").length).toBe(4);
        expect(rows[0].querySelector(".cy-band")).not.toBeNull();
        expect(rows[0].querySelector(".cy-now")).not.toBeNull();
        expect(rows[0].classList.contains("cy-row--bottom")).toBe(true);
        expect(doc.getElementById("todayCycleChip").textContent).toBe("6 of 6 at bottom levels");
        expect(doc.querySelector("#todayCycleHistory .measure-title").textContent).toBe("After past days at 6 of 6");
        expect(doc.querySelectorAll("#todayCycleHistory .cy-stat").length).toBe(3);
    });
});

it("links the diagnostic regime without a risk score", () => {
    const report = {sections: [{chart:"Macro Canary", metrics:{environment:"Dual tightening", funding_bp:-8}}]};
    expect(today.buildBackdrop(report).find(c => c.label === "Macro Canary")).toMatchObject({
        value:"Dual tightening", target:{src:"charts/macro_risk_score.html"}
    });
});

it("keeps elevated credit visible during a recovery", () => {
    const report = {sections: [{chart:"Macro Canary", metrics:{environment:"Easing / narrower credit", elevated:true}}]};
    expect(today.buildBackdrop(report)[0].detail).toContain("Baa elevated");
});

it("leads with BTC impact and explains the drivers", () => {
    const metrics = {environment:"Dual tightening", outlook:"Strong headwind for BTC", explanation:"Rates rose.", elevated:true};
    const card = today.buildBackdrop({sections:[{chart:"Macro Canary", metrics}]})[0];
    expect(card.value).toBe(metrics.outlook);
    expect(card.detail).toContain(metrics.explanation);
    expect(card.detail).toContain("Baa elevated");
});
