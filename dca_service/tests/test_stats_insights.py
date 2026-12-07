"""
/api/stats/insights: the numbers behind the Insights page's four questions.

1. Did my timing beat buying the same money every day?
2. Did the money go in when bitcoin was cheap?
3. Did my own buys do better than the scheduled ones?
4. What do fees cost me?

Market readings for a buy on day D come from day D-1's close: that is what
could be known when the buy was made, so nothing here uses hindsight.
"""
import csv
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from dca_service.models import DCATransaction, ExternalTrade


def _write_market(tmp_path, closes, ahr=None, onchain=None):
    """closes: {date: close}; ahr: {date: ahr999}; onchain: {date: (mvrv, fear_greed)}."""
    ahr = ahr or {}
    onchain = onchain or {}
    metrics = tmp_path / "btc_metrics.csv"
    with open(metrics, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["date", "close_price", "ahr999"])
        writer.writeheader()
        for day in sorted(closes):
            writer.writerow({
                "date": day.isoformat(),
                "close_price": closes[day],
                "ahr999": "" if ahr.get(day) is None else ahr[day],
            })
    with open(tmp_path / "onchain_metrics.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["date", "mvrv", "fear_greed"])
        writer.writeheader()
        for day in sorted(onchain):
            mvrv, fear_greed = onchain[day]
            writer.writerow({
                "date": day.isoformat(),
                "mvrv": "" if mvrv is None else mvrv,
                "fear_greed": "" if fear_greed is None else fear_greed,
            })
    return metrics


def _days(start, count, value):
    return {start + timedelta(days=i): value for i in range(count)}


def _buy(session, day, usd, btc, source="DCA", hour=12, order_id=None, fee_btc=None, is_manual=False):
    tx = DCATransaction(
        status="SUCCESS",
        fiat_amount=usd,
        btc_amount=btc,
        price=usd / btc,
        ahr999=0.0,
        source=source,
        is_manual=is_manual,
        binance_order_id=order_id,
        fee_amount=fee_btc,
        fee_asset="BTC" if fee_btc else None,
        timestamp=datetime(day.year, day.month, day.day, hour, tzinfo=timezone.utc),
    )
    session.add(tx)
    session.commit()
    return tx


def _external(session, day, usd, btc, venue="Kraken Pro", fee_usd=0.0):
    trade = ExternalTrade(
        venue=venue,
        timestamp=datetime(day.year, day.month, day.day, 9, tzinfo=timezone.utc),
        quote_currency="USD",
        quote_amount=usd,
        btc_amount=btc,
        fee_amount=fee_usd,
        fee_currency="USD",
        fx_rate_usd=1.0,
        fee_usd=fee_usd,
    )
    session.add(trade)
    session.commit()
    return trade


def _get(client, metrics_path, **params):
    with patch("dca_service.api.stats_api._resolve_metrics_csv_path", return_value=metrics_path):
        response = client.get("/api/stats/insights", params=params)
    assert response.status_code == 200
    return response.json()


def _band(metric, key):
    return next(band for band in metric["bands"] if band["key"] == key)


def test_timing_compares_your_cost_with_the_same_money_every_day(client: TestClient, session: Session, tmp_path):
    d1 = date(2025, 3, 1)
    closes = {d1: 100.0, d1 + timedelta(1): 200.0, d1 + timedelta(2): 100.0, d1 + timedelta(3): 200.0}
    metrics = _write_market(tmp_path, closes)
    _buy(session, d1, 200.0, 2.0)
    _buy(session, d1 + timedelta(3), 100.0, 0.5)

    timing = _get(client, metrics)["timing"]

    assert timing["available"] is True
    assert timing["window"]["start"] == "2025-03-01"
    assert timing["window"]["end"] == "2025-03-04"
    assert timing["invested_usd"] == pytest.approx(300.0)
    assert timing["avg_cost_usd"] == pytest.approx(120.0)
    daily = next(b for b in timing["benchmarks"] if b["key"] == "daily")
    # $75 a day buys 0.75 + 0.375 + 0.75 + 0.375 = 2.25 BTC
    assert daily["btc"] == pytest.approx(2.25)
    assert daily["avg_cost_usd"] == pytest.approx(300.0 / 2.25)
    assert timing["cost_diff_pct"] == pytest.approx(-10.0)
    assert timing["btc_diff"] == pytest.approx(0.25)
    lump = next(b for b in timing["benchmarks"] if b["key"] == "lump_sum")
    assert lump["avg_cost_usd"] == pytest.approx(100.0)
    weekly = next(b for b in timing["benchmarks"] if b["key"] == "weekly")
    assert weekly["avg_cost_usd"] == pytest.approx(100.0)

    series = timing["series"]
    assert series["dates"] == ["2025-03-01", "2025-03-02", "2025-03-03", "2025-03-04"]
    assert series["your_avg_cost"][0] == pytest.approx(100.0)
    assert series["your_avg_cost"][-1] == pytest.approx(120.0)
    assert series["plain_dca_avg_cost"][1] == pytest.approx(2 / (1 / 100 + 1 / 200))


def test_regular_window_starts_after_the_last_long_pause(client: TestClient, session: Session, tmp_path):
    closes = _days(date(2024, 12, 1), 94, 100.0)
    metrics = _write_market(tmp_path, closes)
    _buy(session, date(2024, 12, 1), 10.0, 0.1)
    _buy(session, date(2025, 3, 1), 100.0, 1.0)
    _buy(session, date(2025, 3, 4), 100.0, 1.0)

    regular = _get(client, metrics)["timing"]["window"]
    assert regular["mode"] == "regular"
    assert regular["start"] == "2025-03-01"
    assert regular["first_buy"] == "2024-12-01"
    assert regular["regular_start"] == "2025-03-01"
    assert regular["excluded_buys"] == 1
    assert regular["excluded_usd"] == pytest.approx(10.0)

    everything = _get(client, metrics, window="all")["timing"]
    assert everything["window"]["mode"] == "all"
    assert everything["window"]["start"] == "2024-12-01"
    assert everything["window"]["excluded_buys"] == 0
    assert everything["invested_usd"] == pytest.approx(210.0)


def test_valuation_reads_the_previous_days_close(client: TestClient, session: Session, tmp_path):
    d0 = date(2025, 3, 1)
    closes = _days(d0, 3, 100.0)
    ahr = {d0: 0.40, d0 + timedelta(1): 0.90, d0 + timedelta(2): 0.90}
    onchain = {d0: (0.9, 10), d0 + timedelta(1): (None, 80), d0 + timedelta(2): (2.6, 80)}
    metrics = _write_market(tmp_path, closes, ahr=ahr, onchain=onchain)
    _buy(session, d0 + timedelta(1), 100.0, 1.0)
    _buy(session, d0 + timedelta(2), 100.0, 1.0)

    valuation = _get(client, metrics)["valuation"]

    assert valuation["available"] is True
    ahr999 = valuation["metrics"]["ahr999"]
    # The 03-02 buy reads 03-01 (0.40), the 03-03 buy reads 03-02 (0.90)
    assert _band(ahr999, "extremely_cheap")["your_usd_share"] == pytest.approx(0.5)
    assert _band(ahr999, "expensive")["your_usd_share"] == pytest.approx(0.5)
    assert _band(ahr999, "extremely_cheap")["market_day_share"] == pytest.approx(0.5)
    assert ahr999["cheap"]["your_usd_share"] == pytest.approx(0.5)
    assert ahr999["cheap"]["market_day_share"] == pytest.approx(0.5)
    assert [band["key"] for band in ahr999["bands"] if band["cheap"]] == ["extremely_cheap", "very_cheap", "cheap"]

    mvrv = valuation["metrics"]["mvrv"]
    # 03-02 has no MVRV yet, so the 03-03 buy falls back to 03-01's 0.9
    assert _band(mvrv, "below_1")["your_usd_share"] == pytest.approx(1.0)

    fear_greed = valuation["metrics"]["fear_greed"]
    assert _band(fear_greed, "extreme_fear")["your_usd_share"] == pytest.approx(0.5)
    assert _band(fear_greed, "extreme_greed")["your_usd_share"] == pytest.approx(0.5)


def test_valuation_averages_the_reading_by_money_and_by_day(client: TestClient, session: Session, tmp_path):
    d0 = date(2025, 3, 1)
    closes = _days(d0, 4, 100.0)
    ahr = {d0: 0.40, d0 + timedelta(1): 0.80, d0 + timedelta(2): 0.60, d0 + timedelta(3): 0.60}
    metrics = _write_market(tmp_path, closes, ahr=ahr)
    # 03-02 reads 03-01 (0.40) with $300; 03-04 reads 03-03 (0.60) with $100
    _buy(session, d0 + timedelta(1), 300.0, 3.0)
    _buy(session, d0 + timedelta(3), 100.0, 1.0)

    ahr999 = _get(client, metrics)["valuation"]["metrics"]["ahr999"]

    assert ahr999["your_avg"] == pytest.approx((300 * 0.40 + 100 * 0.60) / 400)
    # Window 03-02..03-04 reads 03-01..03-03: 0.40, 0.80, 0.60
    assert ahr999["market_avg"] == pytest.approx((0.40 + 0.80 + 0.60) / 3)


def test_valuation_lists_money_per_month_with_that_months_reading(client: TestClient, session: Session, tmp_path):
    closes = _days(date(2025, 1, 31), 30, 100.0)
    ahr = {day: (0.5 if day.month == 1 else 0.7) for day in closes}
    metrics = _write_market(tmp_path, closes, ahr=ahr)
    _buy(session, date(2025, 2, 1), 300.0, 3.0)
    _buy(session, date(2025, 2, 10), 100.0, 1.0)

    monthly = _get(client, metrics)["valuation"]["monthly"]

    assert [m["month"] for m in monthly] == ["2025-02"]
    assert monthly[0]["usd"] == pytest.approx(400.0)
    assert monthly[0]["days"] == 10  # the window covers 02-01..02-10 only
    # Readings for 02-01..02-10 come from 01-31..02-09: one 0.5 and nine 0.7
    assert monthly[0]["ahr999_avg"] == pytest.approx((0.5 + 9 * 0.7) / 10)


def test_own_buys_are_compared_with_the_30_days_before_them(client: TestClient, session: Session, tmp_path):
    start = date(2025, 1, 1)
    closes = _days(start, 40, 100.0)
    metrics = _write_market(tmp_path, closes)
    day = start + timedelta(35)
    _buy(session, day, 110.0, 1.0, source="DCA")
    _buy(session, day, 45.0, 0.5, source="BINANCE", order_id=77, hour=13)
    _buy(session, day, 45.0, 0.5, source="BINANCE", order_id=77, hour=13)
    _external(session, day, 100.0, 1.0)

    own = _get(client, metrics)["own_buys"]

    groups = {g["key"]: g for g in own["groups"]}
    assert groups["scheduled"]["count"] == 1
    assert groups["scheduled"]["vs_30d_avg_pct"] == pytest.approx(10.0)
    assert groups["own"]["count"] == 1  # split fills of one order are one buy
    assert groups["own"]["usd"] == pytest.approx(90.0)
    assert groups["own"]["vs_30d_avg_pct"] == pytest.approx(-10.0)
    assert groups["other"]["count"] == 1
    assert groups["other"]["vs_30d_avg_pct"] == pytest.approx(0.0)

    assert [b["group"] for b in own["buys"]] == ["own", "other"]
    assert own["buys"][1]["venue"] == "Kraken Pro"


def test_costs_show_fees_per_venue_in_basis_points(client: TestClient, session: Session, tmp_path):
    metrics = _write_market(tmp_path, _days(date(2025, 1, 1), 3, 100.0))
    _buy(session, date(2025, 1, 2), 100.0, 1.0, fee_btc=0.0001)  # $0.01 fee
    _external(session, date(2025, 1, 3), 200.0, 2.0, fee_usd=1.0)

    costs = _get(client, metrics)["costs"]

    venues = {v["venue"]: v for v in costs["venues"]}
    assert venues["Binance"]["fee_usd"] == pytest.approx(0.01)
    assert venues["Binance"]["fee_bps"] == pytest.approx(1.0)
    assert venues["Kraken Pro"]["fee_bps"] == pytest.approx(50.0)
    assert costs["fee_usd"] == pytest.approx(1.01)
    assert costs["fee_bps"] == pytest.approx(1.01 / 300.0 * 10000)


def test_no_buys_yet_says_so(client: TestClient, tmp_path):
    metrics = _write_market(tmp_path, _days(date(2025, 1, 1), 3, 100.0))

    data = _get(client, metrics)

    assert data["buy_count"] == 0
    assert data["timing"]["available"] is False
    assert data["timing"]["message"] == "No buys yet."
    assert data["valuation"]["available"] is False


def test_missing_market_data_keeps_the_costs_and_hides_internals(client: TestClient, session: Session, tmp_path):
    _buy(session, date(2025, 1, 2), 100.0, 1.0)
    missing = tmp_path / "nowhere" / "btc_metrics.csv"

    data = _get(client, missing)

    assert data["timing"]["available"] is False
    assert data["timing"]["message"] == "Market prices are not available right now."
    assert "nowhere" not in str(data)
    assert data["costs"]["venues"][0]["venue"] == "Binance"
