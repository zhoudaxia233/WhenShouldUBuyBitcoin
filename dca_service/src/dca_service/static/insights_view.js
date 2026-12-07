/*
 * Headline sentences for the Insights page's four questions.
 *
 * Each function takes a block of /api/stats/insights and returns
 * { text, tone, detail }: one plain sentence, a tone and an optional second
 * sentence. The tone answers the card's yes-or-no question: "good" (yes),
 * "bad" (no), "same" (too close to call) or "neutral" (nothing to compare).
 *
 * Classic script: in the browser it defines window.InsightsView; under tests
 * it exports the same helpers through a CommonJS-style module object.
 */
(function (root, factory) {
    var api = factory();
    if (typeof module === "object" && module && module.exports) {
        module.exports = api;
    } else {
        root.InsightsView = api;
    }
})(typeof window !== "undefined" ? window : this, function () {
    "use strict";

    var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    // Gaps smaller than these read as "about the same"
    var SAME_COST_PCT = 0.5;
    var SAME_READING_PCT = 5;
    var SAME_DISCOUNT_POINTS = 1;
    // A month the window covers for fewer days than this is left out of the month headline
    var MIN_MONTH_DAYS = 15;

    function isNumber(value) {
        return typeof value === "number" && isFinite(value);
    }

    function usd(value, digits) {
        var d = digits === undefined ? 0 : digits;
        return "$" + Number(value).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
    }

    function btc(value) {
        return "₿" + Math.abs(value).toFixed(4);
    }

    function pct(value, digits) {
        return Math.abs(value).toFixed(digits === undefined ? 1 : digits) + "%";
    }

    function share(value) {
        return Math.round(value * 100) + "%";
    }

    function bpsAsPct(bps) {
        return (bps / 100).toFixed(2) + "%";
    }

    function monthName(key) {
        var parts = String(key).split("-");
        return MONTHS[Number(parts[1]) - 1] + " " + parts[0];
    }

    function median(values) {
        var sorted = values.slice().sort(function (a, b) { return a - b; });
        var mid = Math.floor(sorted.length / 2);
        return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
    }

    function unavailable(block) {
        return { text: (block && block.message) || "Not available yet.", tone: "neutral", detail: "" };
    }

    function timingHeadline(timing) {
        if (!timing || !timing.available) return unavailable(timing);
        var diff = timing.cost_diff_pct;
        var rest = " per bitcoin than buying the same money every day.";
        if (Math.abs(diff) < SAME_COST_PCT) {
            return { text: "You paid about the same per bitcoin as buying the same money every day.", tone: "same", detail: "" };
        }
        var more = diff > 0;
        var detail = "";
        if (isNumber(timing.btc_diff) && isNumber(timing.latest_close)) {
            detail = "That is " + btc(timing.btc_diff) + (timing.btc_diff < 0 ? " less" : " more") +
                ", worth " + usd(Math.abs(timing.btc_diff) * timing.latest_close) + " at the latest daily close.";
        }
        return {
            text: "You paid " + pct(diff) + (more ? " more" : " less") + rest,
            tone: more ? "bad" : "good",
            detail: detail
        };
    }

    function reading(value) {
        return Math.abs(value) >= 10 ? String(Math.round(value)) : value.toFixed(2);
    }

    // Every metric here reads lower when bitcoin is cheaper.
    function valuationHeadline(metric) {
        if (!metric || !metric.available) return unavailable(metric);
        var yours = metric.your_avg;
        var days = metric.market_avg;
        if (!isNumber(yours) || !isNumber(days) || days <= 0) {
            return { text: "Not enough " + metric.label + " readings to compare.", tone: "neutral", detail: "" };
        }
        var detail = "Average " + metric.label + ": " + reading(yours) + " for your money, " + reading(days) +
            " for the average day. Lower is cheaper.";
        var gapPct = (yours - days) / days * 100;
        if (Math.abs(gapPct) < SAME_READING_PCT) {
            return { text: "Your money went in about as cheaply as buying on any day.", tone: "same", detail: detail };
        }
        if (gapPct < 0) {
            return { text: "More of your money went in on the cheaper days.", tone: "good", detail: detail };
        }
        return { text: "More of your money went in on the dearer days.", tone: "bad", detail: detail };
    }

    function valuationCheapShare(metric) {
        return share(metric.cheap.your_usd_share) + " of your money went in then, against " +
            share(metric.cheap.market_day_share) + " of the days.";
    }

    function verdictLabel(tone) {
        return { good: "Yes", bad: "No", same: "About the same" }[tone] || "";
    }

    function monthlyHeadline(months) {
        var full = (months || []).filter(function (m) { return !isNumber(m.days) || m.days >= MIN_MONTH_DAYS; });
        var withReading = full.filter(function (m) { return isNumber(m.ahr999_avg); });
        if (withReading.length < 3) return null;
        var cheapest = withReading.reduce(function (a, b) { return b.ahr999_avg < a.ahr999_avg ? b : a; });
        var typical = median(full.map(function (m) { return m.usd; }));
        return {
            text: "The cheapest month was " + monthName(cheapest.month) + " (AHR999 " + cheapest.ahr999_avg.toFixed(2) +
                " on average): you put in " + usd(cheapest.usd) + ", against " + usd(typical) + " in your median month.",
            tone: cheapest.usd >= typical ? "good" : "bad",
            detail: ""
        };
    }

    function discount(value) {
        return pct(value) + (value <= 0 ? " below" : " above");
    }

    function ownBuysHeadline(groups) {
        var byKey = {};
        (groups || []).forEach(function (g) { byKey[g.key] = g; });
        var own = byKey.own;
        var scheduled = byKey.scheduled;
        var ownKnown = own && own.count > 0 && isNumber(own.vs_30d_avg_pct);
        var scheduledKnown = scheduled && scheduled.count > 0 && isNumber(scheduled.vs_30d_avg_pct);
        if (ownKnown && scheduledKnown) {
            var gap = own.vs_30d_avg_pct - scheduled.vs_30d_avg_pct;
            return {
                text: "Your own buys paid " + discount(own.vs_30d_avg_pct) + " the 30 days before them; scheduled buys paid " +
                    discount(scheduled.vs_30d_avg_pct) + ".",
                tone: Math.abs(gap) < SAME_DISCOUNT_POINTS ? "same" : (gap < 0 ? "good" : "bad"),
                detail: ""
            };
        }
        if (ownKnown) {
            return {
                text: "Your own buys paid " + discount(own.vs_30d_avg_pct) + " the 30 days before them. There are no scheduled buys to compare with yet.",
                tone: "neutral",
                detail: ""
            };
        }
        if (scheduledKnown) {
            return {
                text: "Scheduled buys paid " + discount(scheduled.vs_30d_avg_pct) + " the 30 days before them. You have made no buys of your own on Binance.",
                tone: "neutral",
                detail: ""
            };
        }
        return { text: "Not enough price history around your buys yet.", tone: "neutral", detail: "" };
    }

    function costsHeadline(costs) {
        if (!costs || !isNumber(costs.fee_bps)) return { text: "No fees recorded yet.", tone: "neutral", detail: "" };
        var detail = "";
        var venues = (costs.venues || []).filter(function (v) { return isNumber(v.fee_bps); });
        if (venues.length > 1) {
            var sorted = venues.slice().sort(function (a, b) { return b.fee_bps - a.fee_bps; });
            var dearest = sorted[0];
            var cheapest = sorted[sorted.length - 1];
            detail = dearest.venue + " costs the most: " + bpsAsPct(dearest.fee_bps) + " of the money put in there, against " +
                bpsAsPct(cheapest.fee_bps) + " on " + cheapest.venue + ".";
        }
        return {
            text: "Fees took " + bpsAsPct(costs.fee_bps) + " of what you put in: " + usd(costs.fee_usd, 2) + ".",
            tone: "neutral",
            detail: detail
        };
    }

    return {
        timingHeadline: timingHeadline,
        valuationHeadline: valuationHeadline,
        valuationCheapShare: valuationCheapShare,
        verdictLabel: verdictLabel,
        monthlyHeadline: monthlyHeadline,
        ownBuysHeadline: ownBuysHeadline,
        costsHeadline: costsHeadline,
        monthName: monthName,
        usd: usd,
        btc: btc,
        share: share,
        bpsAsPct: bpsAsPct
    };
});
