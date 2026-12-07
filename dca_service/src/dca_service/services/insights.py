"""
Numbers for the Insights page. Each block answers one question:

- timing: did my buys beat putting the same money in every day?
- valuation: did the money go in when bitcoin was cheap?
- own_buys: did my own buys do better than the scheduled ones?
- costs: what do fees cost me?

A buy on day D is judged by the market readings of day D-1, the latest close
known when it was made. Market days are read the same way, so "your money" and
"the market's days" are compared on equal terms and nothing uses hindsight.
"""
import bisect
import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

# A pause longer than this ends a stretch of regular buying.
REGULAR_GAP_DAYS = 60
# How far back a reading may come from when the day before has none (MVRV lags).
READING_LOOKBACK_DAYS = 7
# A buy is compared with the closes of the 30 days before it...
PRIOR_WINDOW_DAYS = 30
# ...when at least this many of them are known.
PRIOR_WINDOW_MIN_DAYS = 20

# [key, label, lower bound (inclusive), upper bound (exclusive)]
# AHR999 bands mirror the fixed tiers in services/dca_engine.py.
AHR999_BANDS = [
    ("extremely_cheap", "Extremely cheap", None, 0.45),
    ("very_cheap", "Very cheap", 0.45, 0.5),
    ("cheap", "Cheap", 0.5, 0.6),
    ("fair", "Fair", 0.6, 0.7),
    ("getting_expensive", "Getting expensive", 0.7, 0.8),
    ("expensive", "Expensive", 0.8, 1.0),
    ("very_expensive", "Very expensive", 1.0, None),
]
MVRV_BANDS = [
    ("below_1", "Below 1", None, 1.0),
    ("1_to_1_5", "1 – 1.5", 1.0, 1.5),
    ("1_5_to_2", "1.5 – 2", 1.5, 2.0),
    ("2_to_2_5", "2 – 2.5", 2.0, 2.5),
    ("2_5_to_3", "2.5 – 3", 2.5, 3.0),
    ("above_3", "3 and above", 3.0, None),
]
# alternative.me's own classification
FEAR_GREED_BANDS = [
    ("extreme_fear", "Extreme fear", None, 25),
    ("fear", "Fear", 25, 45),
    ("neutral", "Neutral", 45, 56),
    ("greed", "Greed", 56, 76),
    ("extreme_greed", "Extreme greed", 76, None),
]

METRICS = {
    "ahr999": {
        "label": "AHR999",
        "bands": AHR999_BANDS,
        "cheap_below": 0.6,
        "cheap_label": "AHR999 was below 0.6",
    },
    "mvrv": {
        "label": "MVRV",
        "bands": MVRV_BANDS,
        "cheap_below": 1.5,
        "cheap_label": "MVRV was below 1.5",
    },
    "fear_greed": {
        "label": "Fear & Greed",
        "bands": FEAR_GREED_BANDS,
        "cheap_below": 45,
        "cheap_label": "Fear & Greed read fear or extreme fear",
    },
}

GROUP_LABELS = {
    "scheduled": "Scheduled buys",
    "own": "Your own buys on Binance",
    "other": "Other exchanges",
}


@dataclass
class Buy:
    key: str  # fills of one order share a key
    timestamp: datetime
    usd: float
    btc: float
    fee_usd: float
    group: str  # scheduled, own or other
    venue: str


@dataclass
class Market:
    closes: Dict[date, float]
    readings: Dict[str, Dict[date, float]]  # metric -> day -> value


def _float(value) -> Optional[float]:
    try:
        number = float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None
    if number is None or number != number:  # NaN
        return None
    return number


def _read_rows(path: Path) -> List[dict]:
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_market(metrics_path: Path) -> Optional[Market]:
    """Daily closes and readings; onchain_metrics.csv sits next to the metrics CSV."""
    try:
        rows = _read_rows(metrics_path)
    except OSError:
        return None

    closes: Dict[date, float] = {}
    readings: Dict[str, Dict[date, float]] = {key: {} for key in METRICS}
    for row in rows:
        try:
            day = date.fromisoformat(row.get("date") or "")
        except ValueError:
            continue
        close = _float(row.get("close_price"))
        if close and close > 0:
            closes[day] = close
        ahr999 = _float(row.get("ahr999"))
        if ahr999 is not None and ahr999 > 0:
            readings["ahr999"][day] = ahr999

    try:
        onchain_rows = _read_rows(metrics_path.parent / "onchain_metrics.csv")
    except OSError:
        onchain_rows = []
    for row in onchain_rows:
        try:
            day = date.fromisoformat(row.get("date") or "")
        except ValueError:
            continue
        for key in ("mvrv", "fear_greed"):
            value = _float(row.get(key))
            if value is not None:
                readings[key][day] = value

    if not closes:
        return None
    return Market(closes=closes, readings=readings)


class _Lookup:
    """The latest value strictly before a day, at most READING_LOOKBACK_DAYS old."""

    def __init__(self, values: Dict[date, float]):
        self.days = sorted(values)
        self.values = values

    def before(self, day: date) -> Optional[float]:
        index = bisect.bisect_left(self.days, day) - 1
        if index < 0:
            return None
        found = self.days[index]
        if (day - found).days > READING_LOOKBACK_DAYS:
            return None
        return self.values[found]


def _band_key(bands, value: float) -> str:
    for key, _label, low, high in bands:
        if (low is None or value >= low) and (high is None or value < high):
            return key
    return bands[-1][0]


def _utc_day(ts: datetime) -> date:
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc).date()


def _merge(buys: List[Buy]) -> List[dict]:
    """One row per order: split fills of one order become one buy."""
    merged: Dict[str, dict] = {}
    for buy in buys:
        row = merged.get(buy.key)
        if row is None:
            row = merged[buy.key] = {
                "timestamp": buy.timestamp,
                "usd": 0.0,
                "btc": 0.0,
                "fee_usd": 0.0,
                "group": buy.group,
                "venue": buy.venue,
            }
        row["timestamp"] = min(row["timestamp"], buy.timestamp)
        row["usd"] += buy.usd
        row["btc"] += buy.btc
        row["fee_usd"] += buy.fee_usd
    rows = sorted(merged.values(), key=lambda r: r["timestamp"])
    for row in rows:
        row["day"] = _utc_day(row["timestamp"])
        row["price"] = row["usd"] / row["btc"]
    return rows


def _window(rows: List[dict], mode: str) -> dict:
    days = sorted({row["day"] for row in rows})
    regular_start = days[0]
    for previous, current in zip(days, days[1:]):
        if (current - previous).days > REGULAR_GAP_DAYS:
            regular_start = current
    start = days[0] if mode == "all" else regular_start
    excluded = [row for row in rows if row["day"] < start]
    return {
        "mode": "all" if mode == "all" else "regular",
        "start": start,
        "end": days[-1],
        "first_buy": days[0].isoformat(),
        "regular_start": regular_start.isoformat(),
        "excluded_buys": len(excluded),
        "excluded_usd": sum(row["usd"] for row in excluded),
    }


def _benchmark(key: str, label: str, invested: float, prices: List[float], your_btc: float) -> dict:
    per_buy = invested / len(prices)
    btc = sum(per_buy / price for price in prices)
    avg_cost = invested / btc
    your_cost = invested / your_btc
    return {
        "key": key,
        "label": label,
        "buys": len(prices),
        "btc": btc,
        "avg_cost_usd": avg_cost,
        "cost_diff_pct": (your_cost / avg_cost - 1.0) * 100.0,
        "btc_diff": your_btc - btc,
    }


def _timing(rows: List[dict], window: dict, market: Market) -> dict:
    start, end = window["start"], window["end"]
    in_window = [row for row in rows if start <= row["day"] <= end]
    market_days = sorted(day for day in market.closes if start <= day <= end)
    if len(market_days) < 2:
        return {"available": False, "message": "Not enough days of prices to compare yet."}

    invested = sum(row["usd"] for row in in_window)
    your_btc = sum(row["btc"] for row in in_window)
    prices = [market.closes[day] for day in market_days]
    weekly = [market.closes[day] for day in market_days if (day - market_days[0]).days % 7 == 0]

    benchmarks = [
        _benchmark("daily", "Same money, every day", invested, prices, your_btc),
        _benchmark("weekly", "Same money, once a week", invested, weekly, your_btc),
        _benchmark("lump_sum", "All of it on the first day", invested, prices[:1], your_btc),
    ]
    daily = benchmarks[0]

    series_dates, your_avg, plain_avg, series_price = [], [], [], []
    cum_usd = cum_btc = inverse_sum = 0.0
    index = 0
    for count, day in enumerate(market_days, start=1):
        while index < len(in_window) and in_window[index]["day"] <= day:
            cum_usd += in_window[index]["usd"]
            cum_btc += in_window[index]["btc"]
            index += 1
        inverse_sum += 1.0 / market.closes[day]
        series_dates.append(day.isoformat())
        series_price.append(market.closes[day])
        your_avg.append(cum_usd / cum_btc if cum_btc > 0 else None)
        plain_avg.append(count / inverse_sum)

    latest_day = max(market.closes)
    return {
        "available": True,
        "window": {
            **window,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "days": len(market_days),
            "prices_through": market_days[-1].isoformat(),
        },
        "buys": len(in_window),
        "invested_usd": invested,
        "btc": your_btc,
        "avg_cost_usd": invested / your_btc,
        "benchmarks": benchmarks,
        "cost_diff_pct": daily["cost_diff_pct"],
        "btc_diff": daily["btc_diff"],
        "latest_close": market.closes[latest_day],
        "latest_close_date": latest_day.isoformat(),
        "series": {
            "dates": series_dates,
            "price": series_price,
            "your_avg_cost": your_avg,
            "plain_dca_avg_cost": plain_avg,
        },
    }


def _valuation(rows: List[dict], window: dict, market: Market) -> dict:
    start, end = window["start"], window["end"]
    in_window = [row for row in rows if start <= row["day"] <= end]
    market_days = [day for day in sorted(market.closes) if start <= day <= end]
    lookups = {key: _Lookup(values) for key, values in market.readings.items()}

    metrics = {}
    for key, spec in METRICS.items():
        lookup = lookups[key]
        bands = spec["bands"]
        usd_by_band = {band[0]: 0.0 for band in bands}
        days_by_band = {band[0]: 0 for band in bands}
        cheap_usd = 0.0
        cheap_days = 0
        read_usd = 0.0
        read_days = 0
        usd_weighted_sum = 0.0
        day_sum = 0.0
        for row in in_window:
            value = lookup.before(row["day"])
            if value is None:
                continue
            usd_by_band[_band_key(bands, value)] += row["usd"]
            read_usd += row["usd"]
            usd_weighted_sum += value * row["usd"]
            if value < spec["cheap_below"]:
                cheap_usd += row["usd"]
        for day in market_days:
            value = lookup.before(day)
            if value is None:
                continue
            days_by_band[_band_key(bands, value)] += 1
            read_days += 1
            day_sum += value
            if value < spec["cheap_below"]:
                cheap_days += 1

        total_usd = sum(row["usd"] for row in in_window)
        available = read_usd > 0 and read_days > 0
        metrics[key] = {
            "label": spec["label"],
            "available": available,
            "covered_usd_share": (read_usd / total_usd) if total_usd > 0 else 0.0,
            # Lower is cheaper for every metric here
            "your_avg": (usd_weighted_sum / read_usd) if read_usd > 0 else None,
            "market_avg": (day_sum / read_days) if read_days > 0 else None,
            "bands": [
                {
                    "key": band_key,
                    "label": band_label,
                    "low": low,
                    "high": high,
                    "cheap": high is not None and high <= spec["cheap_below"],
                    "your_usd": usd_by_band[band_key],
                    "your_usd_share": (usd_by_band[band_key] / read_usd) if read_usd > 0 else 0.0,
                    "market_days": days_by_band[band_key],
                    "market_day_share": (days_by_band[band_key] / read_days) if read_days > 0 else 0.0,
                }
                for band_key, band_label, low, high in bands
            ],
            "cheap": {
                "label": spec["cheap_label"],
                "your_usd_share": (cheap_usd / read_usd) if read_usd > 0 else 0.0,
                "market_day_share": (cheap_days / read_days) if read_days > 0 else 0.0,
            },
        }

    monthly = []
    month = date(start.year, start.month, 1)
    ahr_lookup = lookups["ahr999"]
    while month <= end:
        key = month.strftime("%Y-%m")
        usd = sum(row["usd"] for row in in_window if row["day"].strftime("%Y-%m") == key)
        readings = [
            value
            for value in (ahr_lookup.before(day) for day in market_days if day.strftime("%Y-%m") == key)
            if value is not None
        ]
        monthly.append({
            "month": key,
            "days": sum(1 for day in market_days if day.strftime("%Y-%m") == key),
            "usd": usd,
            "buys": sum(1 for row in in_window if row["day"].strftime("%Y-%m") == key),
            "ahr999_avg": (sum(readings) / len(readings)) if readings else None,
        })
        month = (month + timedelta(days=32)).replace(day=1)

    return {
        "available": any(metric["available"] for metric in metrics.values()),
        "metrics": metrics,
        "monthly": monthly,
    }


def _vs_prior_closes(row: dict, market: Market) -> Optional[float]:
    day = row["day"]
    closes = [
        market.closes[d]
        for d in (day - timedelta(days=offset) for offset in range(1, PRIOR_WINDOW_DAYS + 1))
        if d in market.closes
    ]
    if len(closes) < PRIOR_WINDOW_MIN_DAYS:
        return None
    average = sum(closes) / len(closes)
    return (row["price"] / average - 1.0) * 100.0


def _own_buys(rows: List[dict], market: Optional[Market]) -> dict:
    lookups = {key: _Lookup(values) for key, values in market.readings.items()} if market else {}
    groups = {key: {"count": 0, "usd": 0.0, "btc": 0.0, "weighted": 0.0, "weighted_usd": 0.0} for key in GROUP_LABELS}
    buys = []
    for row in rows:
        vs_prior = _vs_prior_closes(row, market) if market else None
        group = groups[row["group"]]
        group["count"] += 1
        group["usd"] += row["usd"]
        group["btc"] += row["btc"]
        if vs_prior is not None:
            group["weighted"] += vs_prior * row["usd"]
            group["weighted_usd"] += row["usd"]
        if row["group"] != "scheduled":
            buys.append({
                "time": row["timestamp"].isoformat(),
                "group": row["group"],
                "venue": row["venue"],
                "usd": row["usd"],
                "btc": row["btc"],
                "price": row["price"],
                "vs_30d_avg_pct": vs_prior,
                **{key: lookups[key].before(row["day"]) if lookups else None for key in METRICS},
            })
    buys.reverse()  # newest first
    return {
        "groups": [
            {
                "key": key,
                "label": GROUP_LABELS[key],
                "count": group["count"],
                "usd": group["usd"],
                "avg_cost_usd": (group["usd"] / group["btc"]) if group["btc"] > 0 else None,
                "vs_30d_avg_pct": (group["weighted"] / group["weighted_usd"]) if group["weighted_usd"] > 0 else None,
            }
            for key, group in groups.items()
        ],
        "buys": buys,
    }


def _costs(rows: List[dict]) -> dict:
    venues: Dict[str, dict] = {}
    for row in rows:
        venue = venues.setdefault(row["venue"], {"venue": row["venue"], "count": 0, "usd": 0.0, "fee_usd": 0.0})
        venue["count"] += 1
        venue["usd"] += row["usd"]
        venue["fee_usd"] += row["fee_usd"]
    for venue in venues.values():
        venue["fee_bps"] = (venue["fee_usd"] / venue["usd"] * 10000.0) if venue["usd"] > 0 else None
    invested = sum(row["usd"] for row in rows)
    fees = sum(row["fee_usd"] for row in rows)
    return {
        "invested_usd": invested,
        "fee_usd": fees,
        "fee_bps": (fees / invested * 10000.0) if invested > 0 else None,
        "venues": sorted(venues.values(), key=lambda v: v["usd"], reverse=True),
    }


def build_insights(buys: List[Buy], market: Optional[Market], window_mode: str = "regular") -> dict:
    rows = _merge([buy for buy in buys if buy.usd > 0 and buy.btc > 0])
    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "buy_count": len(rows),
        "own_buys": _own_buys(rows, market),
        "costs": _costs(rows),
    }
    if not rows:
        unavailable = {"available": False, "message": "No buys yet."}
        return {**result, "timing": unavailable, "valuation": dict(unavailable)}
    if market is None:
        unavailable = {"available": False, "message": "Market prices are not available right now."}
        return {**result, "timing": unavailable, "valuation": dict(unavailable)}

    window = _window(rows, window_mode)
    return {
        **result,
        "timing": _timing(rows, window, market),
        "valuation": _valuation(rows, window, market),
    }
