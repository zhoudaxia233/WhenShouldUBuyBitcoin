"""
The average cost is the money spent on recorded buys over the BTC held now, so
what a withdrawal loses in fees on the way to cold storage raises it.

When more BTC is held than the buys account for (coins bought before the
records, or Binance trades past its 1000-trade window), the held BTC has no
full cost, so the average falls back to the BTC the buys brought.
"""
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest

from dca_service.models import GlobalSettings


@pytest.fixture(autouse=True)
def no_price_fetch(monkeypatch):
    monkeypatch.setattr(
        "whenshouldubuybitcoin.data_fetcher.get_realtime_btc_price",
        lambda: (datetime.now(timezone.utc), 110000.0),
    )


def _summary(client, session, *, hot: float, cold: float, bought_btc: float, cost: float):
    from dca_service.api import wallet_api

    settings = session.get(GlobalSettings, 1)
    settings.cold_wallet_balance = cold
    session.add(settings)
    session.commit()
    binance = AsyncMock()
    binance.get_spot_balances.return_value = {"BTC": hot}
    binance.get_current_price.return_value = 110000.0
    binance.get_btc_buys.return_value = [
        {"btc": bought_btc, "quote_amount": cost, "currency": "USD", "day": date(2026, 12, 1)}
    ]
    with patch.object(wallet_api, "_get_binance_client", return_value=binance):
        return client.get("/api/wallet/summary").json()


def test_withdrawal_fee_raises_the_average_cost(client, session):
    # 0.04 BTC bought for $2000; 0.0002 BTC lost as the fee on the way to cold storage
    data = _summary(client, session, hot=0.0, cold=0.0398, bought_btc=0.04, cost=2000.0)

    assert data["avg_buy_price"] == pytest.approx(2000.0 / 0.0398)
    assert data["avg_buy_price_counts_fees"] is True
    # The Binance figure alone stays the average trade price
    assert data["hot_wallet_avg_price"] == pytest.approx(50000.0)


def test_held_btc_without_recorded_cost_falls_back_to_bought_btc(client, session):
    # 0.1 BTC in cold storage from before the records: no cost to spread over it
    data = _summary(client, session, hot=0.04, cold=0.1, bought_btc=0.04, cost=2000.0)

    assert data["avg_buy_price"] == pytest.approx(2000.0 / 0.04)
    assert data["avg_buy_price_counts_fees"] is False


def test_nothing_lost_gives_the_same_average_either_way(client, session):
    data = _summary(client, session, hot=0.04, cold=0.0, bought_btc=0.04, cost=2000.0)

    assert data["avg_buy_price"] == pytest.approx(50000.0)
    assert data["avg_buy_price_counts_fees"] is True


def test_stats_page_says_whether_fees_are_counted():
    from pathlib import Path

    html = (Path(__file__).parents[1] / "src/dca_service/templates/stats.html").read_text()
    assert "avg_buy_price_counts_fees" in html


def test_label_says_fees_raise_the_cost():
    # "已扣" (deducted) read as fees lowering the price; losing coins to fees raises it
    from pathlib import Path

    html = (Path(__file__).parents[1] / "src/dca_service/templates/stats.html").read_text()
    assert "按实际到手的币计，含手续费损耗" in html
    assert "Per BTC actually held, fees included" in html
    assert "已扣" not in html
