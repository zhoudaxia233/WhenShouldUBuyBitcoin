"""
Binance buys of BTC on every pair the owner has used (USDC, FDUSD, USDT, EUR)
and with a card ("Buy Crypto"), counted in the cost basis. Euros are converted
at the ECB rate of the trade's day, like buys on other exchanges.
"""
import asyncio
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest

from dca_service.services import fx_rates
from dca_service.services.binance_client import BinanceClient
from dca_service.services.fx_rates import FxRate, FxUnavailable

JAN_7 = int(datetime(2025, 1, 7, 10, tzinfo=timezone.utc).timestamp() * 1000)
NOV_3 = int(datetime(2025, 11, 3, 9, tzinfo=timezone.utc).timestamp() * 1000)


@pytest.fixture(autouse=True)
def fresh_auto_invest_cache():
    from dca_service.services import binance_client

    binance_client._auto_invest_closed.clear()
    yield
    binance_client._auto_invest_closed.clear()


def _trade(qty, price, buyer=True, ms=JAN_7):
    return {"qty": str(qty), "price": str(price), "isBuyer": buyer, "time": ms,
            "commission": "0", "commissionAsset": "BTC"}


def _card(source, fiat, crypto, obtained, status="Completed", ms=JAN_7):
    return {"sourceAmount": str(source), "fiatCurrency": fiat, "cryptoCurrency": crypto,
            "obtainAmount": str(obtained), "status": status, "createTime": ms, "totalFee": "10"}


def _plan(btc, usdc, status="SUCCESS", asset="BTC", fee="0", ms=JAN_7):
    return {"targetAsset": asset, "targetAssetAmount": str(btc), "transactionStatus": status,
            "sourceAsset": "USDC", "sourceAssetAmount": str(usdc), "transactionFee": fee,
            "transactionFeeUnit": "USDC", "transactionDateTime": ms}


async def _buys(responses, client=None, calls=None):
    client = client or BinanceClient("k", "s")

    async def fake_request(method, endpoint, params=None, signed=False):
        if calls is not None:
            calls.append((endpoint, dict(params or {})))
        if endpoint == "/sapi/v1/lending/auto-invest/history/list":
            assert params["endTime"] - params["startTime"] < 181 * 86400000
            rows = [r for r in responses.get("plans", [])
                    if params["startTime"] <= r["transactionDateTime"] <= params["endTime"]]
            size = params["size"]
            return {"total": len(rows), "list": rows[(params["current"] - 1) * size:params["current"] * size]}
        if endpoint == "/api/v3/myTrades":
            return responses.get(params["symbol"], [])
        if endpoint == "/sapi/v1/fiat/payments":
            cards = responses.get("cards", [])
            return {"data": cards[params["page"] - 1] if params["page"] <= len(cards) else []}
        raise AssertionError(endpoint)

    with patch.object(client, "_request", side_effect=fake_request):
        buys = await client.get_btc_buys()
    return buys


def test_buys_come_from_every_pair_and_card_purchases():
    buys = asyncio.run(_buys({
        "BTCUSDC": [_trade(0.01, 50000.0), _trade(0.005, 60000.0, buyer=False)],
        "BTCFDUSD": [_trade(0.00129, 96993.14)],
        "BTCEUR": [_trade(0.00261, 93297.96, ms=NOV_3)],
        "cards": [[
            _card(500.0, "EUR", "BTC", 0.00515356),
            _card(500.0, "EUR", "USDC", 496.77),  # stablecoin, not BTC
            _card(50.0, "EUR", "BTC", 0.0005, status="Failed"),
        ]],
    }))

    got = sorted((b["btc"], b["quote_amount"], b["currency"], b["day"]) for b in buys)
    assert got == sorted([
        (0.01, pytest.approx(500.0), "USD", date(2025, 1, 7)),
        (0.00129, pytest.approx(0.00129 * 96993.14), "USD", date(2025, 1, 7)),
        (0.00261, pytest.approx(0.00261 * 93297.96), "EUR", date(2025, 11, 3)),
        # A card buy costs the whole amount paid, its fee included
        (0.00515356, 500.0, "EUR", date(2025, 1, 7)),
    ])


def test_auto_invest_purchases_count_with_their_fee():
    feb_5 = int(datetime(2026, 2, 5, 13, tzinfo=timezone.utc).timestamp() * 1000)
    buys = asyncio.run(_buys({"plans": [
        _plan(0.00027878, 20.0, fee="0.02", ms=feb_5),
        _plan(0.0004, 30.0, status="FAILED", ms=feb_5),
        _plan(0.1, 30.0, asset="ETH", ms=feb_5),
        _plan(0.0003, 25.0),  # a year earlier, in another window
    ]}))

    got = sorted((b["btc"], b["quote_amount"], b["currency"], b["day"]) for b in buys)
    assert got == [
        (0.00027878, pytest.approx(20.02), "USD", date(2026, 2, 5)),
        (0.0003, pytest.approx(25.0), "USD", date(2025, 1, 7)),
    ]


def test_auto_invest_pages_within_a_window():
    plans = [_plan(0.0001, 10.0, ms=JAN_7 + i * 1000) for i in range(150)]
    buys = asyncio.run(_buys({"plans": plans}))

    assert len(buys) == 150


def test_closed_auto_invest_windows_are_read_once():
    client = BinanceClient("k", "s")
    first, second = [], []
    asyncio.run(_buys({"plans": [_plan(0.0003, 25.0)]}, client=client, calls=first))
    asyncio.run(_buys({"plans": [_plan(0.0003, 25.0)]}, client=client, calls=second))

    plan_calls = lambda calls: [c for c in calls if c[0].endswith("auto-invest/history/list")]
    assert len(plan_calls(first)) > 3
    assert len(plan_calls(second)) == 1  # only the window that is still open


def test_card_purchases_are_read_page_by_page():
    page = [_card(1.0, "EUR", "USDC", 1.0)] * 499 + [_card(500.0, "EUR", "BTC", 0.005)]
    buys = asyncio.run(_buys({"cards": [page, [_card(100.0, "EUR", "BTC", 0.001)]]}))

    assert sorted(b["btc"] for b in buys) == [0.001, 0.005]


@pytest.fixture
def wallet_env(monkeypatch, client):
    from dca_service.api import wallet_api

    monkeypatch.setattr(
        "whenshouldubuybitcoin.data_fetcher.get_realtime_btc_price",
        lambda: (datetime.now(timezone.utc), 90000.0),
    )
    rate_days = []

    def fake_rate(day):
        rate_days.append(day)
        return FxRate(rate=1.10, date=day.isoformat())

    monkeypatch.setattr(fx_rates, "eur_usd_rate", fake_rate)

    def summary(buys, hot):
        binance = AsyncMock()
        binance.get_spot_balances.return_value = {"BTC": hot}
        binance.get_current_price.return_value = 90000.0
        binance.get_btc_buys.return_value = buys
        with patch.object(wallet_api, "_get_binance_client", return_value=binance):
            return client.get("/api/wallet/summary").json()

    return summary, rate_days


def test_euro_buys_count_at_the_rate_of_their_day(wallet_env):
    summary, rate_days = wallet_env
    data = summary([
        {"btc": 0.01, "quote_amount": 500.0, "currency": "USD", "day": date(2025, 1, 7)},
        {"btc": 0.005, "quote_amount": 400.0, "currency": "EUR", "day": date(2025, 11, 3)},
    ], hot=0.015)

    assert rate_days == [date(2025, 11, 3)]
    assert data["avg_buy_price"] == pytest.approx((500.0 + 400.0 * 1.10) / 0.015)
    assert data["hot_wallet_avg_price"] == pytest.approx((500.0 + 400.0 * 1.10) / 0.015)


def test_cost_basis_is_blank_when_a_euro_rate_is_missing(wallet_env, monkeypatch):
    summary, _ = wallet_env

    def no_rate(day):
        raise FxUnavailable("down")

    monkeypatch.setattr(fx_rates, "eur_usd_rate", no_rate)
    data = summary([{"btc": 0.005, "quote_amount": 400.0, "currency": "EUR", "day": date(2025, 11, 3)}], hot=0.005)

    assert data["avg_buy_price"] == 0.0
    assert data["total_btc"] == pytest.approx(0.005)


def test_cost_basis_is_blank_for_a_currency_it_cannot_convert(wallet_env):
    summary, _ = wallet_env
    data = summary([{"btc": 0.005, "quote_amount": 400.0, "currency": "GBP", "day": date(2025, 11, 3)}], hot=0.005)

    assert data["avg_buy_price"] == 0.0
