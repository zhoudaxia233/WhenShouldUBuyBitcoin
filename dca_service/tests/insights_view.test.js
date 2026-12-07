// Headline sentences for the Insights page's four questions.
// Each turns the numbers from /api/stats/insights into one plain sentence and
// a tone (good, bad or neutral) that colours it.

import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";

function loadView() {
    const source = readFileSync(
        join(process.cwd(), "dca_service", "src", "dca_service", "static", "insights_view.js"),
        "utf8",
    );
    const module = { exports: {} };
    new Function("module", source)(module);
    return module.exports;
}

const view = loadView();

describe("timing headline", () => {
    const base = { available: true, btc_diff: -0.0102, latest_close: 90000, cost_diff_pct: 3.32 };

    it("says when you paid more than buying every day", () => {
        const h = view.timingHeadline(base);
        expect(h.tone).toBe("bad");
        expect(h.text).toBe("You paid 3.3% more per bitcoin than buying the same money every day.");
        expect(h.detail).toBe("That is ₿0.0102 less, worth $918 at the latest daily close.");
    });

    it("says when you paid less", () => {
        const h = view.timingHeadline({ ...base, cost_diff_pct: -12.7, btc_diff: 0.0301 });
        expect(h.tone).toBe("good");
        expect(h.text).toBe("You paid 12.7% less per bitcoin than buying the same money every day.");
        expect(h.detail).toBe("That is ₿0.0301 more, worth $2,709 at the latest daily close.");
    });

    it("calls a gap under half a percent the same", () => {
        const h = view.timingHeadline({ ...base, cost_diff_pct: 0.3 });
        expect(h.tone).toBe("same");
        expect(h.text).toBe("You paid about the same per bitcoin as buying the same money every day.");
    });

    it("passes on the server's message when there is nothing to compare", () => {
        const h = view.timingHeadline({ available: false, message: "No buys yet." });
        expect(h).toEqual({ text: "No buys yet.", tone: "neutral", detail: "" });
    });
});

describe("valuation headline", () => {
    // Every metric here reads lower when bitcoin is cheaper
    const metric = {
        available: true,
        label: "AHR999",
        your_avg: 0.52,
        market_avg: 0.58,
        cheap: { label: "AHR999 was below 0.6", your_usd_share: 0.53, market_day_share: 0.75 },
    };

    it("says yes when the money-weighted reading is lower than the average day's", () => {
        const h = view.valuationHeadline(metric);
        expect(h.tone).toBe("good");
        expect(h.text).toBe("More of your money went in on the cheaper days.");
        expect(h.detail).toBe("Average AHR999: 0.52 for your money, 0.58 for the average day. Lower is cheaper.");
    });

    it("says no when it is higher", () => {
        const h = view.valuationHeadline({ ...metric, your_avg: 0.63 });
        expect(h.tone).toBe("bad");
        expect(h.text).toBe("More of your money went in on the dearer days.");
    });

    it("calls a gap under 5% of the average day the same", () => {
        const h = view.valuationHeadline({ ...metric, your_avg: 0.56 });
        expect(h.tone).toBe("same");
        expect(h.text).toBe("Your money went in about as cheaply as buying on any day.");
    });

    it("still compares when every day was cheap", () => {
        // The case that read as a non-answer: 100% of the money against 100% of the days
        const h = view.valuationHeadline({
            ...metric,
            label: "MVRV",
            your_avg: 1.08,
            market_avg: 1.24,
            cheap: { label: "MVRV was below 1.5", your_usd_share: 1, market_day_share: 1 },
        });
        expect(h.tone).toBe("good");
        expect(view.valuationCheapShare({ cheap: { your_usd_share: 1, market_day_share: 1 } }))
            .toBe("100% of your money went in then, against 100% of the days.");
    });

    it("rounds Fear & Greed to whole points", () => {
        const h = view.valuationHeadline({
            ...metric,
            label: "Fear & Greed",
            your_avg: 31.4,
            market_avg: 42.8,
            cheap: { label: "Fear & Greed read fear or extreme fear", your_usd_share: 0.6, market_day_share: 0.4 },
        });
        expect(h.detail).toBe("Average Fear & Greed: 31 for your money, 43 for the average day. Lower is cheaper.");
    });
});

describe("verdict label", () => {
    it("answers the question in a word", () => {
        expect(view.verdictLabel("good")).toBe("Yes");
        expect(view.verdictLabel("bad")).toBe("No");
        expect(view.verdictLabel("same")).toBe("About the same");
    });

    it("says nothing when there is nothing to compare", () => {
        expect(view.verdictLabel("neutral")).toBe("");
        expect(view.verdictLabel(undefined)).toBe("");
    });
});

describe("monthly headline", () => {
    const months = [
        { month: "2025-11", usd: 7094, ahr999_avg: 0.69, days: 27 },
        { month: "2025-12", usd: 3841, ahr999_avg: 0.6, days: 31 },
        { month: "2026-01", usd: 4920, ahr999_avg: 0.62, days: 31 },
        { month: "2026-02", usd: 3635, ahr999_avg: 0.38, days: 28 },
        { month: "2026-03", usd: 460, ahr999_avg: 0.41, days: 31 },
    ];

    it("names the cheapest month and what went in then", () => {
        const h = view.monthlyHeadline(months);
        expect(h.text).toBe("The cheapest month was Feb 2026 (AHR999 0.38 on average): you put in $3,635, against $3,841 in your median month.");
    });

    it("leaves out months the window covers only in part", () => {
        const withStub = [...months, { month: "2026-04", usd: 39, ahr999_avg: 0.35, days: 3 }];
        expect(view.monthlyHeadline(withStub).text).toBe(view.monthlyHeadline(months).text);
    });

    it("needs three months to say anything", () => {
        expect(view.monthlyHeadline(months.slice(0, 2))).toBeNull();
    });
});

describe("own buys headline", () => {
    const groups = [
        { key: "scheduled", count: 40, vs_30d_avg_pct: -2.6 },
        { key: "own", count: 12, vs_30d_avg_pct: -10.3 },
        { key: "other", count: 0, vs_30d_avg_pct: null },
    ];

    it("compares your own buys with the scheduled ones", () => {
        const h = view.ownBuysHeadline(groups);
        expect(h.text).toBe("Your own buys paid 10.3% below the 30 days before them; scheduled buys paid 2.6% below.");
        expect(h.tone).toBe("good");
    });

    it("warns when your own buys paid more", () => {
        const h = view.ownBuysHeadline([
            { key: "scheduled", count: 40, vs_30d_avg_pct: -2.6 },
            { key: "own", count: 12, vs_30d_avg_pct: 4.1 },
        ]);
        expect(h.text).toBe("Your own buys paid 4.1% above the 30 days before them; scheduled buys paid 2.6% below.");
        expect(h.tone).toBe("bad");
    });

    it("calls a gap under one point the same", () => {
        const h = view.ownBuysHeadline([
            { key: "scheduled", count: 40, vs_30d_avg_pct: -2.6 },
            { key: "own", count: 12, vs_30d_avg_pct: -3.1 },
        ]);
        expect(h.tone).toBe("same");
    });

    it("speaks of one group when the other has no buys", () => {
        const h = view.ownBuysHeadline([
            { key: "scheduled", count: 0, vs_30d_avg_pct: null },
            { key: "own", count: 12, vs_30d_avg_pct: -10.3 },
        ]);
        expect(h.text).toBe("Your own buys paid 10.3% below the 30 days before them. There are no scheduled buys to compare with yet.");
        expect(h.tone).toBe("neutral");
    });
});

describe("costs headline", () => {
    it("states fees in basis points and dollars", () => {
        const h = view.costsHeadline({
            fee_usd: 23.43,
            fee_bps: 9.58,
            venues: [{ venue: "Binance", fee_bps: 9.58, usd: 24460 }],
        });
        expect(h.text).toBe("Fees took 0.10% of what you put in: $23.43.");
        expect(h.detail).toBe("");
    });

    it("names the dearest venue when there are several", () => {
        const h = view.costsHeadline({
            fee_usd: 1.01,
            fee_bps: 33.7,
            venues: [
                { venue: "Kraken Pro", fee_bps: 50, usd: 200 },
                { venue: "Binance", fee_bps: 1, usd: 100 },
            ],
        });
        expect(h.text).toBe("Fees took 0.34% of what you put in: $1.01.");
        expect(h.detail).toBe("Kraken Pro costs the most: 0.50% of the money put in there, against 0.01% on Binance.");
    });
});

describe("Chinese", () => {
    const zh = loadView();
    zh.setLang("zh");

    it("answers the questions in Chinese once the page is switched", () => {
        const h = zh.timingHeadline({ available: true, btc_diff: -0.0102, latest_close: 90000, cost_diff_pct: 3.32 });
        expect(h.text).toBe("每个比特币你多付了 3.3%，比起把同样的钱分到每天买。");
        expect(zh.verdictLabel("good")).toBe("是");
        expect(zh.verdictLabel("same")).toBe("差不多");
        expect(zh.monthName("2025-03")).toBe("2025年3月");
    });

    it("translates the server's labels and keeps names it does not know", () => {
        expect(zh.label("Extremely cheap")).toBe("极便宜");
        expect(zh.label("Kraken Pro")).toBe("Kraken Pro");
    });

    it("leaves the English page alone", () => {
        expect(view.label("Extremely cheap")).toBe("Extremely cheap");
        expect(view.verdictLabel("good")).toBe("Yes");
    });
});
