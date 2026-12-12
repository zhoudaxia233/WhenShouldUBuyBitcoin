/*
 * Today view: turns the live valuation check and the daily report into the
 * verdict, the three action rows, the readings against past cycle bottoms,
 * the ahr999 meter and the market backdrop.
 *
 * Classic script: in the browser it defines window.TodayView; under tests it
 * exports the same helpers through a CommonJS-style module object.
 */
(function (root, factory) {
    var api = factory();
    if (typeof module === "object" && module && module.exports) {
        module.exports = api;
    } else {
        root.TodayView = api;
    }
})(typeof self !== "undefined" ? self : this, function () {
    "use strict";

    // ---- Pure helpers (unit tested) ----

    function shortDate(isoDate) {
        if (!isoDate) return "";
        var date = new Date(String(isoDate).slice(0, 10) + "T00:00:00Z");
        if (isNaN(date.getTime())) return "";
        return date.toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
    }

    function onePlace(value) {
        return (Math.round(value * 10) / 10).toFixed(1);
    }

    var STALE_AFTER_DAYS = 7;

    var CYCLE_PANEL = { anchor: "todayCycle", title: "Versus past cycle bottoms" };

    function daysBetween(isoDate, now) {
        var then = new Date(String(isoDate).slice(0, 10) + "T00:00:00Z");
        var today = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
        return Math.round((today - then.getTime()) / 86400000);
    }

    function onchainAction(onchain, now) {
        var score = Math.round(onchain.score);
        var notCheap = onchain.zone === "Watch";
        var action = {
            tone: notCheap ? "warn" : "good",
            title: "On-chain signals: " + (notCheap ? "not cheap yet" : onchain.zone.toLowerCase()) + " (" + score + "/100)",
            detail: "Sentiment gauge, not a buy signal · " + shortDate(onchain.date),
            target: {
                src: "charts/bottom_signals.html?v=" + encodeURIComponent(onchain.date),
                title: "On-chain bottom signals",
            },
        };
        var age = daysBetween(onchain.date, now);
        if (age > STALE_AFTER_DAYS) {
            action.tone = "stale";
            action.detail = "Last reading " + shortDate(onchain.date) + ", " + age + " days old";
        }
        return action;
    }

    // ---- Readings against past cycle bottoms ----
    //
    // Six price-only readings, so all of them move with the live price. Each
    // is compared with what it read at the 2015, 2018 and 2022 bear-market
    // bottoms and the March 2020 crash low. Those values are fixed history:
    // 200-week and 2-year averages need closes from before this site's price
    // file starts (Sep 2014), so they were computed once from the full
    // BTC-USD history. ahr999 is the site's own series at those dates (its
    // 2015 value from the same full history). A reading counts as "at a
    // bottom level" below its threshold.
    var BOTTOM_YEARS = ["2015", "2018", "2020", "2022"];
    var DAY_MS = 86400000;
    var CYCLE_MEASURES = [
        { key: "ma200w", label: "Price ÷ 200-week average", bottoms: [0.92, 1.02, 0.90, 0.66], threshold: 1.0, lo: 0.4, hi: 1.6 },
        { key: "ma2y", label: "Price ÷ 2-year average", bottoms: [0.49, 0.57, 0.68, 0.41], threshold: 0.7, lo: 0.3, hi: 1.6 },
        { key: "dca", label: "Price ÷ 200-day DCA cost", bottoms: [0.44, 0.53, 0.58, 0.73], threshold: 0.8, lo: 0.3, hi: 1.6 },
        { key: "ahr999", label: "ahr999", bottoms: [0.10, 0.20, 0.21, 0.22], threshold: 0.45, lo: 0, hi: 1.4 },
        { key: "rsiw", label: "Weekly RSI", bottoms: [32.1, 30.4, 46.1, 31.4], threshold: 35, lo: 15, hi: 85 },
        { key: "drawdown", label: "Fall from peak", bottoms: [-84, -83, -75, -77], threshold: -60, lo: -95, hi: 0 },
    ];
    // Days from the cycle peak to the bottom in the three bear markets
    var BEAR_BOTTOM_DAYS = "363–410";
    var BUY_ZONE_COUNT = 4;

    // What followed past days (2012 to Dec 2025) by how many of the six
    // readings were at bottom levels: the next year's return, and how far
    // price fell first within that year. Daily data from 2010 on.
    var CYCLE_HISTORY = [
        { days: 2691, up: 1566, median: 36, lowest: -83, fellMedian: -23, fellWorst: -83, years: [2014, 2025] },
        { days: 503, up: 422, median: 84, lowest: -56, fellMedian: -16, fellWorst: -59, years: [2014, 2025] },
        { days: 266, up: 225, median: 81, lowest: -45, fellMedian: -28, fellWorst: -58, years: [2014, 2023] },
        { days: 314, up: 284, median: 104, lowest: -39, fellMedian: -13, fellWorst: -54, years: [2014, 2023] },
        { days: 142, up: 133, median: 91, lowest: -34, fellMedian: -11, fellWorst: -51, years: [2014, 2023] },
        { days: 163, up: 163, median: 112, lowest: 13, fellMedian: -6, fellWorst: -34, years: [2015, 2023] },
        { days: 112, up: 112, median: 42, lowest: 13, fellMedian: -19, fellWorst: -30, years: [2015, 2020, 2022] },
    ];

    function isoDay(date) {
        return date.toISOString().slice(0, 10);
    }

    function signedPercent(value) {
        var rounded = Math.round(value);
        if (rounded === 0) return "0%";
        return (rounded < 0 ? "−" : "+") + Math.abs(rounded) + "%";
    }

    function count(value) {
        return value.toLocaleString("en-US");
    }

    // Weekly closes, weeks ending on Sunday (UTC); the live price closes the current week
    function weeklyCloses(history, price, now) {
        var todayKey = isoDay(now);
        var closes = [];
        var lastWeek = null;
        history.forEach(function (row) {
            if (!row.date || row.date >= todayKey || !isFinite(row.close)) return;
            var day = new Date(row.date + "T00:00:00Z");
            var weekEnd = Math.floor(day.getTime() / DAY_MS) + (7 - day.getUTCDay()) % 7;
            if (weekEnd === lastWeek) {
                closes[closes.length - 1] = row.close;
            } else {
                closes.push(row.close);
                lastWeek = weekEnd;
            }
        });
        var current = Math.floor(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()) / DAY_MS);
        current += (7 - now.getUTCDay()) % 7;
        if (current === lastWeek) {
            closes[closes.length - 1] = price;
        } else {
            closes.push(price);
        }
        return closes;
    }

    // Wilder's RSI of the last value
    function rsi(values, period) {
        if (values.length < period + 1) return null;
        var gain = 0;
        var loss = 0;
        for (var i = 1; i <= period; i++) {
            var first = values[i] - values[i - 1];
            if (first > 0) gain += first; else loss -= first;
        }
        gain /= period;
        loss /= period;
        for (var j = period + 1; j < values.length; j++) {
            var delta = values[j] - values[j - 1];
            gain = (gain * (period - 1) + Math.max(delta, 0)) / period;
            loss = (loss * (period - 1) + Math.max(-delta, 0)) / period;
        }
        if (loss === 0) return gain === 0 ? 50 : 100;
        return 100 - 100 / (1 + gain / loss);
    }

    // Average of the last n - 1 closes and the live price, or null without enough history
    function liveAverage(closes, price, n) {
        if (closes.length < n - 1) return null;
        var sum = price;
        for (var i = closes.length - (n - 1); i < closes.length; i++) sum += closes[i];
        return sum / n;
    }

    function historyCard(atBottom) {
        var past = CYCLE_HISTORY[atBottom];
        var years = past.years.length > 2 ? past.years.join(", ") : past.years[0] + "–" + past.years[1];
        return {
            title: "After past days at " + atBottom + " of 6",
            sub: count(past.days) + " days · " + years,
            stats: [
                { label: "Higher 1 year later", value: count(past.up) + " / " + count(past.days), detail: "" },
                { label: "1-year gain", value: signedPercent(past.median), detail: "median · lowest " + signedPercent(past.lowest) },
                { label: "Fell further first", value: signedPercent(past.fellMedian), detail: "median · worst " + signedPercent(past.fellWorst) },
            ],
        };
    }

    function buildCycle(input) {
        var now = input.now || new Date();
        var price = input.price;
        var todayKey = isoDay(now);
        var past = input.history.filter(function (row) {
            return row.date && row.date < todayKey && isFinite(row.close) && row.close > 0;
        });
        var closes = past.map(function (row) { return row.close; });

        var peak = price;
        var peakDate = todayKey;
        past.forEach(function (row) {
            if (row.close > peak) {
                peak = row.close;
                peakDate = row.date;
            }
        });
        var daysSincePeak = Math.round((Date.parse(todayKey + "T00:00:00Z") - Date.parse(peakDate + "T00:00:00Z")) / DAY_MS);
        var weeklyRsi = rsi(weeklyCloses(past, price, now), 14);
        var ma200w = liveAverage(closes, price, 1400);
        var ma2y = liveAverage(closes, price, 730);

        var readings = {
            ma200w: ma200w && { value: price / ma200w, text: (price / ma200w).toFixed(2) + "×", note: "Average " + usd(ma200w) },
            ma2y: ma2y && { value: price / ma2y, text: (price / ma2y).toFixed(2) + "×", note: "Average " + usd(ma2y) },
            dca: input.ratioDCA && { value: input.ratioDCA, text: input.ratioDCA.toFixed(2) + "×", note: "Cost " + usd(input.dcaCost) },
            ahr999: input.ahr999 != null && { value: input.ahr999, text: input.ahr999.toFixed(2), note: "Includes the power-law trend" },
            rsiw: weeklyRsi != null && { value: weeklyRsi, text: onePlace(weeklyRsi), note: null },
            drawdown: { value: (price / peak - 1) * 100, text: null, note: null },
        };
        var dd = readings.drawdown;
        dd.text = signedPercent(dd.value);
        dd.note = daysSincePeak === 0 ? "At a new high" : "Day " + daysSincePeak + " · past bear-market bottoms came on day " + BEAR_BOTTOM_DAYS;

        var rows = [];
        CYCLE_MEASURES.forEach(function (measure) {
            var reading = readings[measure.key];
            if (!reading) return;
            var lowest = Math.min.apply(null, measure.bottoms);
            var highest = Math.max.apply(null, measure.bottoms);
            if (measure.key === "rsiw") {
                reading.note = reading.value < lowest
                    ? "Lower than at any past bottom"
                    : "Past bottoms " + Math.round(lowest) + "–" + Math.round(highest);
            }
            rows.push({
                key: measure.key,
                label: measure.label,
                value: reading.value,
                text: reading.text,
                note: reading.note,
                lo: measure.lo,
                hi: measure.hi,
                threshold: measure.threshold,
                bottoms: measure.bottoms.map(function (value, i) { return { year: BOTTOM_YEARS[i], value: value }; }),
                atBottom: reading.value < measure.threshold,
            });
        });
        var atBottom = rows.filter(function (row) { return row.atBottom; }).length;
        return { rows: rows, count: atBottom, total: rows.length, history: historyCard(atBottom) };
    }

    // Average 8-hour funding rate, annualised in percent; positive: longs pay shorts
    function annualFunding(rates) {
        if (!Array.isArray(rates) || rates.length === 0) return null;
        var values = rates.map(function (r) { return parseFloat(r.fundingRate); }).filter(isFinite);
        if (values.length === 0) return null;
        var mean = values.reduce(function (sum, v) { return sum + v; }, 0) / values.length;
        return mean * 3 * 365 * 100;
    }

    // Plain DCA is the baseline. In a backtest without look-ahead the ahr999
    // tilt beat it by only a few percent, so ahr999 informs but never sets
    // the verdict; the verdict follows how many of the six cycle readings are
    // at past bottom levels. The power-law trend counts only inside ahr999.
    var BACKTEST_VIEW = { tab: "backtest", title: "Backtest" };

    function buildVerdict(status, onchain, now) {
        now = now || new Date();
        var cycle = status.cycle;
        var inZone = cycle.count >= BUY_ZONE_COUNT;
        var headline = inZone
            ? "In the buy zone. A good time to add extra."
            : "Keep buying steadily. Not in the buy zone yet.";

        var actions = [{
            tone: "good",
            title: "Regular DCA: keep going",
            detail: "Signals barely beat it in our backtest · See results",
            target: BACKTEST_VIEW,
        }];

        var reading = cycle.count + " of " + cycle.total + " readings at past cycle-bottom levels";
        if (inZone) {
            actions.push({ tone: "good", title: "Extra buy: yes", detail: reading, target: CYCLE_PANEL });
        } else {
            actions.push({ tone: "warn", title: "Extra buy: not yet", detail: reading + " \u00b7 " + BUY_ZONE_COUNT + " needed", target: CYCLE_PANEL });
        }

        if (onchain) {
            actions.push(onchainAction(onchain, now));
        }

        return { headline: headline, actions: actions };
    }

    function cheaperThanShare(percentile) {
        return Math.round(100 - Math.min(100, Math.max(0, percentile)));
    }

    // Dial centre (200, 200), needle length 130; 0 points left, 100 right.
    function needlePoint(share) {
        var clamped = Math.min(100, Math.max(0, share));
        var angle = Math.PI * (1 - clamped / 100);
        return { x: 200 + 130 * Math.cos(angle), y: 200 - 130 * Math.sin(angle) };
    }

    function sectionMetrics(report, chart) {
        var sections = (report && report.sections) || [];
        for (var i = 0; i < sections.length; i++) {
            if (sections[i].chart === chart) return sections[i].metrics || null;
        }
        return null;
    }

    function signedBillions(value) {
        var rounded = Math.round(Math.abs(value));
        return (value < 0 ? "−" : "+") + rounded + " bn";
    }

    function mvrvCard(report, now) {
        var onchain = sectionMetrics(report, "On-Chain Bottom Signals");
        if (!onchain || onchain.mvrv == null || !onchain.data_date) return null;
        var age = daysBetween(onchain.data_date, now);
        return {
            label: "MVRV",
            value: onchain.mvrv.toFixed(2),
            detail: age > STALE_AFTER_DAYS
                ? "Last reading " + shortDate(onchain.data_date) + ", " + age + " days old"
                : "On-chain \u00b7 " + shortDate(onchain.data_date),
            target: {
                src: "charts/bottom_signals.html?v=" + encodeURIComponent(onchain.data_date),
                title: "On-chain bottom signals",
            },
        };
    }

    function fundingCard(annualPercent) {
        if (annualPercent == null || !isFinite(annualPercent)) return null;
        return {
            label: "Futures funding",
            value: signedPercent(annualPercent) + " a year",
            detail: "30-day average \u00b7 " + (annualPercent < 0 ? "shorts paying" : "longs paying"),
            target: null,
        };
    }

    // Context next to the cycle readings. MVRV and funding turned early in
    // past bear markets, so they sit here rather than in the count.
    function buildBackdrop(report, funding, now) {
        now = now || new Date();
        var cards = [];
        var ma = sectionMetrics(report, "MA Cross Analysis");
        if (ma && ma.regime) {
            var bullish = ma.regime === "bullish";
            cards.push({
                label: "Moving averages",
                value: bullish ? "Bullish" : "Bearish",
                detail: bullish ? "Golden cross " + shortDate(ma.last_golden_cross) : "Death cross " + shortDate(ma.last_death_cross),
                target: { src: "charts/ma_cross_analysis.html", title: "MA Cross Analysis" },
            });
        }
        var sentiment = sectionMetrics(report, "Supplemental Bottoming Signals");
        if (sentiment && sentiment.fear_greed_value != null) {
            cards.push({
                label: "Fear & Greed",
                value: Math.round(sentiment.fear_greed_value) + " · " + sentiment.fear_greed_classification,
                detail: "Crowd sentiment index",
                target: null,
            });
        }
        [mvrvCard(report, now), fundingCard(funding)].forEach(function (card) {
            if (card) cards.push(card);
        });
        var liquidity = sectionMetrics(report, "Net Liquidity");
        if (liquidity && liquidity.net_liquidity_90d_delta != null) {
            var delta = liquidity.net_liquidity_90d_delta;
            cards.push({
                label: "Net liquidity",
                value: delta < 0 ? "Falling" : delta > 0 ? "Rising" : "Flat",
                detail: signedBillions(delta) + " in 90 days",
                target: { src: "charts/net_liquidity.html", title: "Net Liquidity" },
            });
        }
        var stress = sectionMetrics(report, "Funding & Credit Stress");
        var canary = sectionMetrics(report, "Macro Canary");
        if (canary) {
            cards.push({
                label: "Macro Canary",
                guidance: canary.guidance,
                value: canary.outlook || canary.environment,
                detail: (canary.explanation ||
                    (canary.funding_bp == null ? "Repo unavailable" : "SOFR − IORB " + canary.funding_bp.toFixed(1) + " bp")) +
                    (canary.elevated ? " · Baa elevated" : ""),
                target: { src: "charts/macro_risk_score.html", title: "Macro Canary" },
            });
        } else if (stress && stress.stress_flags != null) {
            cards.push({
                label: "Funding & credit",
                value: stress.stress_flags === 0 ? "Calm" : "Stressed",
                detail: stress.stress_flags + " of 3 stress signs",
                target: { src: "charts/funding_credit_stress.html", title: "Funding & Credit Stress" },
            });
        }
        return cards;
    }

    function onchainFromReport(report) {
        var metrics = sectionMetrics(report, "On-Chain Bottom Signals");
        if (!metrics || metrics.composite_score == null) return null;
        return { score: metrics.composite_score, zone: metrics.zone, date: metrics.data_date };
    }

    // ---- Browser rendering ----

    var CHECK_ICON = '<path d="M3 8.5l3 3 7-7" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"></path>';
    var WAIT_ICON = '<circle cx="8" cy="8" r="5.5" fill="none" stroke="currentColor" stroke-width="1.8"></circle><path d="M8 5.5V8l1.8 1.2" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"></path>';

    function byId(id) {
        return document.getElementById(id);
    }

    function setText(id, text) {
        var el = byId(id);
        if (el) el.textContent = text;
    }

    function usd(value) {
        return "$" + Math.round(value).toLocaleString("en-US");
    }

    function setChip(id, text, tone) {
        var el = byId(id);
        if (!el) return;
        el.textContent = text;
        el.className = "chip chip--" + tone;
    }

    var CHEVRON = '<svg class="link-chevron" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M6 3l5 5-5 5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg>';
    var ACTION_ICONS = { good: CHECK_ICON, warn: WAIT_ICON, stale: WAIT_ICON };

    function textSpan(className, text) {
        var span = document.createElement("span");
        span.className = className;
        span.textContent = text;
        return span;
    }

    // Opens the chart or page that backs a summary item in the full-screen viewer
    function linkTo(control, target, label) {
        control.type = "button";
        control.setAttribute("aria-label", label + ". Open " + target.title);
        control.addEventListener("click", function () {
            if (target.tab) {
                window.switchMainTab(target.tab);
            } else if (target.anchor) {
                document.getElementById(target.anchor).scrollIntoView({ behavior: "smooth", block: "start" });
            } else {
                window.openChartFullscreen(target.src, target.title, control);
            }
        });
        control.insertAdjacentHTML("beforeend", CHEVRON);
    }

    function renderActions(actions) {
        var list = byId("todayActions");
        if (!list) return;
        list.innerHTML = "";
        actions.forEach(function (action) {
            var item = document.createElement("li");
            var control = document.createElement(action.target ? "button" : "div");
            control.className = "today-action today-action--" + action.tone + (action.target ? " today-action--link" : "");
            var dot = document.createElement("span");
            dot.className = "today-action-dot today-action-dot--" + action.tone;
            dot.innerHTML = '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">' + ACTION_ICONS[action.tone] + "</svg>";
            var text = document.createElement("span");
            text.className = "today-action-text";
            text.appendChild(textSpan("today-action-title", action.title));
            text.appendChild(textSpan("today-action-detail", action.detail));
            control.appendChild(dot);
            control.appendChild(text);
            if (action.target) {
                linkTo(control, action.target, action.title + ", " + action.detail);
            }
            item.appendChild(control);
            list.appendChild(item);
        });
    }

    function renderHeadline(headline) {
        var el = byId("todayHeadline");
        if (!el) return;
        el.innerHTML = "";
        // One sentence per line
        headline.split(/(?<=\.)\s+/).forEach(function (sentence) {
            var line = document.createElement("span");
            line.className = "today-headline-line";
            // Non-breaking hyphen keeps "deep-value" on one line on phones
            line.textContent = sentence.replace(/-/g, "\u2011");
            el.appendChild(line);
        });
    }

    function priceTime(fetchedAt) {
        var date = new Date(fetchedAt);
        if (isNaN(date.getTime())) return "";
        return date.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit", hour12: false, timeZoneName: "short" });
    }

    function renderStatus(status, onchain) {
        var verdict = buildVerdict(status, onchain);
        renderHeadline(verdict.headline);
        renderActions(verdict.actions);

        setText("todayPrice", "$" + status.price.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
        setText("todayPriceMeta", [status.priceSource, priceTime(status.fetchedAt)].filter(Boolean).join(" · "));

        var share = cheaperThanShare(status.ahr999Percentile);
        var tip = needlePoint(share);
        var needle = byId("todayNeedle");
        if (needle) {
            needle.setAttribute("x2", tip.x.toFixed(1));
            needle.setAttribute("y2", tip.y.toFixed(1));
        }
        var meter = byId("todayMeter");
        if (meter) meter.setAttribute("aria-label", "ahr999 meter: cheaper than " + share + "% of days");
        setText("todayAhr999", status.ahr999.toFixed(3));
        setText("todayCheaper", "cheaper than " + share + "% of days");
        var zone = status.ahr999Zone.zone;
        // Neutral colour: ahr999 informs the reader but no longer drives the verdict
        setChip("todayAhrChip", zone === "bottom" ? "Bottom zone" : zone === "watch" ? "Watch zone" : "DCA zone", "neutral");

        renderCycle(status.cycle);

        var today = byId("today-tab");
        if (today) today.setAttribute("data-state", "ready");
    }

    function renderStatusError() {
        var today = byId("today-tab");
        if (today) today.setAttribute("data-state", "error");
        setText("todayHeadline", "The live price could not be loaded.");
    }

    function trackPosition(value, row) {
        var share = (value - row.lo) / (row.hi - row.lo) * 100;
        return Math.max(0, Math.min(100, share)).toFixed(1) + "%";
    }

    function cycleRow(row) {
        var item = document.createElement("div");
        item.className = "cy-row" + (row.atBottom ? " cy-row--bottom" : "");
        var name = document.createElement("div");
        name.className = "cy-name";
        name.appendChild(textSpan("cy-label", row.label));
        name.appendChild(textSpan("cy-note", row.note));
        item.appendChild(name);

        var track = document.createElement("div");
        track.className = "cy-track";
        track.setAttribute("aria-hidden", "true");
        var values = row.bottoms.map(function (b) { return b.value; });
        var band = textSpan("cy-band", "");
        var left = parseFloat(trackPosition(Math.min.apply(null, values), row));
        var right = parseFloat(trackPosition(Math.max.apply(null, values), row));
        band.style.left = left + "%";
        band.style.width = (right - left) + "%";
        track.appendChild(textSpan("cy-axis", ""));
        track.appendChild(band);
        var limit = textSpan("cy-limit", "");
        limit.style.left = trackPosition(row.threshold, row);
        track.appendChild(limit);
        row.bottoms.forEach(function (b) {
            var dot = textSpan("cy-dot", "");
            dot.style.left = trackPosition(b.value, row);
            dot.title = b.year + " bottom: " + b.value;
            track.appendChild(dot);
        });
        var marker = textSpan("cy-now", "");
        marker.style.left = trackPosition(row.value, row);
        track.appendChild(marker);
        item.appendChild(track);

        var value = textSpan("cy-value mono", row.text);
        value.setAttribute("aria-label", row.label + " " + row.text + (row.atBottom ? ", at a past bottom level" : ""));
        item.appendChild(value);
        return item;
    }

    function renderCycle(cycle) {
        var list = byId("todayCycleRows");
        if (!list || !cycle) return;
        list.innerHTML = "";
        cycle.rows.forEach(function (row) { list.appendChild(cycleRow(row)); });
        setChip("todayCycleChip", cycle.count + " of " + cycle.total + " at bottom levels", cycle.count >= BUY_ZONE_COUNT ? "good" : "neutral");

        var card = byId("todayCycleHistory");
        if (!card) return;
        card.innerHTML = "";
        var head = document.createElement("div");
        head.className = "measure-head";
        var title = document.createElement("h2");
        title.className = "measure-title";
        title.textContent = cycle.history.title;
        head.appendChild(title);
        card.appendChild(head);
        card.appendChild(textSpan("cy-history-sub", cycle.history.sub));
        var stats = document.createElement("div");
        stats.className = "cy-stats";
        cycle.history.stats.forEach(function (stat) {
            var box = document.createElement("div");
            box.className = "cy-stat";
            box.appendChild(textSpan("cy-stat-label", stat.label));
            box.appendChild(textSpan("cy-stat-value mono", stat.value));
            if (stat.detail) box.appendChild(textSpan("cy-stat-detail", stat.detail));
            stats.appendChild(box);
        });
        card.appendChild(stats);
    }

    // The report and the funding rate arrive separately; each redraws the backdrop
    var backdrop = { report: null, funding: null };

    function renderFunding(rates) {
        backdrop.funding = annualFunding(rates);
        renderBackdrop(backdrop.report);
    }

    function renderBackdrop(report) {
        backdrop.report = report;
        var grid = byId("todayBackdrop");
        if (!grid) return;
        grid.innerHTML = "";
        buildBackdrop(report, backdrop.funding).forEach(function (card) {
            var item = document.createElement(card.target ? "button" : "div");
            item.className = "backdrop-card" + (card.target ? " backdrop-card--link" : "");
            item.appendChild(textSpan("backdrop-label", card.label));
            item.appendChild(textSpan("backdrop-value", card.value));
            item.appendChild(textSpan("backdrop-detail", card.detail));
            if (card.guidance) item.appendChild(textSpan("backdrop-guidance", card.guidance));
            if (card.target) {
                const description = [card.value, card.detail, card.guidance].filter(Boolean).join(" ");
                linkTo(item, card.target, card.label + ": " + description);
            }
            grid.appendChild(item);
        });
    }

    return {
        buildVerdict: buildVerdict,
        cheaperThanShare: cheaperThanShare,
        needlePoint: needlePoint,
        buildBackdrop: buildBackdrop,
        buildCycle: buildCycle,
        weeklyCloses: weeklyCloses,
        annualFunding: annualFunding,
        renderFunding: renderFunding,
        onchainFromReport: onchainFromReport,
        renderStatus: renderStatus,
        renderStatusError: renderStatusError,
        renderBackdrop: renderBackdrop,
    };
});
