/*
 * Headline sentences for the Insights page's four questions.
 *
 * Each function takes a block of /api/stats/insights and returns
 * { text, tone, detail }: one plain sentence, a tone and an optional second
 * sentence. The tone answers the card's yes-or-no question: "good" (yes),
 * "bad" (no), "same" (too close to call) or "neutral" (nothing to compare).
 *
 * setLang("zh") switches every sentence and server label to Chinese.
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

    var lang = "en";
    // The server's labels and messages, in Chinese; names such as venues are kept
    var ZH = {
        "Extremely cheap": "极便宜", "Very cheap": "很便宜", "Cheap": "便宜", "Fair": "合理",
        "Getting expensive": "偏贵", "Expensive": "贵", "Very expensive": "很贵",
        "Below 1": "低于 1", "3 and above": "3 及以上",
        "Extreme fear": "极度恐惧", "Fear": "恐惧", "Neutral": "中性", "Greed": "贪婪", "Extreme greed": "极度贪婪",
        "Fear & Greed": "恐惧贪婪指数",
        "AHR999 was below 0.6": "AHR999 低于 0.6",
        "MVRV was below 1.5": "MVRV 低于 1.5",
        "Fear & Greed read fear or extreme fear": "恐惧贪婪指数处于恐惧或极度恐惧",
        "Scheduled buys": "定投买入",
        "Your own buys on Binance": "你在 Binance 上自己的买入",
        "Other exchanges": "其他交易所",
        "Same money, every day": "同样的钱，每天买",
        "Same money, once a week": "同样的钱，每周买一次",
        "All of it on the first day": "第一天全部买入",
        "Not enough days of prices to compare yet.": "价格的天数还不够，暂时没法比较。",
        "No buys yet.": "还没有买入。",
        "Market prices are not available right now.": "现在拿不到市场价格。",
        "Not available yet.": "暂时还没有数据。"
    };

    function setLang(value) {
        lang = value === "zh" ? "zh" : "en";
    }

    function tr(en, zh) {
        return lang === "zh" ? zh : en;
    }

    function label(text) {
        return lang === "zh" && ZH[text] ? ZH[text] : text;
    }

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
        if (lang === "zh") return parts[0] + "年" + Number(parts[1]) + "月";
        return MONTHS[Number(parts[1]) - 1] + " " + parts[0];
    }

    function median(values) {
        var sorted = values.slice().sort(function (a, b) { return a - b; });
        var mid = Math.floor(sorted.length / 2);
        return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
    }

    function unavailable(block) {
        return { text: label((block && block.message) || "Not available yet."), tone: "neutral", detail: "" };
    }

    function timingHeadline(timing) {
        if (!timing || !timing.available) return unavailable(timing);
        var diff = timing.cost_diff_pct;
        if (Math.abs(diff) < SAME_COST_PCT) {
            return {
                text: tr("You paid about the same per bitcoin as buying the same money every day.",
                    "每个比特币你付的价钱，和把同样的钱分到每天买差不多。"),
                tone: "same",
                detail: ""
            };
        }
        var more = diff > 0;
        var detail = "";
        if (isNumber(timing.btc_diff) && isNumber(timing.latest_close)) {
            var fewer = timing.btc_diff < 0;
            var worth = usd(Math.abs(timing.btc_diff) * timing.latest_close);
            detail = tr("That is " + btc(timing.btc_diff) + (fewer ? " less" : " more") + ", worth " + worth + " at the latest daily close.",
                "也就是" + (fewer ? "少" : "多") + "得到 " + btc(timing.btc_diff) + "，按最近一天的收盘价值 " + worth + "。");
        }
        return {
            text: tr("You paid " + pct(diff) + (more ? " more" : " less") + " per bitcoin than buying the same money every day.",
                "每个比特币你" + (more ? "多" : "少") + "付了 " + pct(diff) + "，比起把同样的钱分到每天买。"),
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
        var name = label(metric.label);
        if (!isNumber(yours) || !isNumber(days) || days <= 0) {
            return { text: tr("Not enough " + name + " readings to compare.", name + " 的读数不够，没法比较。"), tone: "neutral", detail: "" };
        }
        var detail = tr("Average " + name + ": " + reading(yours) + " for your money, " + reading(days) + " for the average day. Lower is cheaper.",
            "平均 " + name + "：你的钱 " + reading(yours) + "，平均每天 " + reading(days) + "。越低越便宜。");
        var gapPct = (yours - days) / days * 100;
        if (Math.abs(gapPct) < SAME_READING_PCT) {
            return { text: tr("Your money went in about as cheaply as buying on any day.", "你的钱投进去时的便宜程度，和随便哪天买差不多。"), tone: "same", detail: detail };
        }
        if (gapPct < 0) {
            return { text: tr("More of your money went in on the cheaper days.", "你更多的钱是在便宜的日子投进去的。"), tone: "good", detail: detail };
        }
        return { text: tr("More of your money went in on the dearer days.", "你更多的钱是在贵的日子投进去的。"), tone: "bad", detail: detail };
    }

    function valuationCheapShare(metric) {
        var yours = share(metric.cheap.your_usd_share);
        var days = share(metric.cheap.market_day_share);
        return tr(yours + " of your money went in then, against " + days + " of the days.",
            "你 " + yours + " 的钱是这时投入的，而这样的日子占 " + days + "。");
    }

    function verdictLabel(tone) {
        var words = lang === "zh" ? { good: "是", bad: "否", same: "差不多" } : { good: "Yes", bad: "No", same: "About the same" };
        return words[tone] || "";
    }

    function monthlyHeadline(months) {
        var full = (months || []).filter(function (m) { return !isNumber(m.days) || m.days >= MIN_MONTH_DAYS; });
        var withReading = full.filter(function (m) { return isNumber(m.ahr999_avg); });
        if (withReading.length < 3) return null;
        var cheapest = withReading.reduce(function (a, b) { return b.ahr999_avg < a.ahr999_avg ? b : a; });
        var typical = median(full.map(function (m) { return m.usd; }));
        return {
            text: tr("The cheapest month was " + monthName(cheapest.month) + " (AHR999 " + cheapest.ahr999_avg.toFixed(2) +
                " on average): you put in " + usd(cheapest.usd) + ", against " + usd(typical) + " in your median month.",
                "最便宜的月份是 " + monthName(cheapest.month) + "（AHR999 平均 " + cheapest.ahr999_avg.toFixed(2) +
                "）：你那个月投入 " + usd(cheapest.usd) + "，而你按中位数一个月投入 " + usd(typical) + "。"),
            tone: cheapest.usd >= typical ? "good" : "bad",
            detail: ""
        };
    }

    function discount(value) {
        return tr(pct(value) + (value <= 0 ? " below" : " above"), (value <= 0 ? "低 " : "高 ") + pct(value));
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
                text: tr("Your own buys paid " + discount(own.vs_30d_avg_pct) + " the 30 days before them; scheduled buys paid " +
                    discount(scheduled.vs_30d_avg_pct) + ".",
                    "你自己的买入比之前 30 天均价" + discount(own.vs_30d_avg_pct) + "；定投买入" + discount(scheduled.vs_30d_avg_pct) + "。"),
                tone: Math.abs(gap) < SAME_DISCOUNT_POINTS ? "same" : (gap < 0 ? "good" : "bad"),
                detail: ""
            };
        }
        if (ownKnown) {
            return {
                text: tr("Your own buys paid " + discount(own.vs_30d_avg_pct) + " the 30 days before them. There are no scheduled buys to compare with yet.",
                    "你自己的买入比之前 30 天均价" + discount(own.vs_30d_avg_pct) + "。还没有定投买入可以比较。"),
                tone: "neutral",
                detail: ""
            };
        }
        if (scheduledKnown) {
            return {
                text: tr("Scheduled buys paid " + discount(scheduled.vs_30d_avg_pct) + " the 30 days before them. You have made no buys of your own on Binance.",
                    "定投买入比之前 30 天均价" + discount(scheduled.vs_30d_avg_pct) + "。你还没有在 Binance 上自己买过。"),
                tone: "neutral",
                detail: ""
            };
        }
        return { text: tr("Not enough price history around your buys yet.", "你买入前后的价格历史还不够。"), tone: "neutral", detail: "" };
    }

    function costsHeadline(costs) {
        if (!costs || !isNumber(costs.fee_bps)) return { text: tr("No fees recorded yet.", "还没有记录到手续费。"), tone: "neutral", detail: "" };
        var detail = "";
        var venues = (costs.venues || []).filter(function (v) { return isNumber(v.fee_bps); });
        if (venues.length > 1) {
            var sorted = venues.slice().sort(function (a, b) { return b.fee_bps - a.fee_bps; });
            var dearest = sorted[0];
            var cheapest = sorted[sorted.length - 1];
            detail = tr(dearest.venue + " costs the most: " + bpsAsPct(dearest.fee_bps) + " of the money put in there, against " +
                bpsAsPct(cheapest.fee_bps) + " on " + cheapest.venue + ".",
                dearest.venue + " 费率最高：占在那里投入的钱的 " + bpsAsPct(dearest.fee_bps) + "，" + cheapest.venue + " 是 " + bpsAsPct(cheapest.fee_bps) + "。");
        }
        return {
            text: tr("Fees took " + bpsAsPct(costs.fee_bps) + " of what you put in: " + usd(costs.fee_usd, 2) + ".",
                "手续费占你投入的 " + bpsAsPct(costs.fee_bps) + "：" + usd(costs.fee_usd, 2) + "。"),
            tone: "neutral",
            detail: detail
        };
    }

    return {
        setLang: setLang,
        tr: tr,
        label: label,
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
