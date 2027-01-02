from unittest.mock import patch

import pytest
from fastapi import HTTPException
from sqlmodel import select

from dca_service.api import stats_api
from dca_service.auth.dependencies import get_current_user
from dca_service.models import DCATransaction, User
from dca_service.services import fx_rates

URL = "/api/watch-holding"
POSITION = {"currency": "EUR", "cost": 5000, "btc": 0.1}


@pytest.fixture(autouse=True)
def fx(monkeypatch):
    monkeypatch.setattr(stats_api, "_watch_fx_cache", None)
    with patch.object(fx_rates, "eur_usd_rate", return_value=fx_rates.FxRate(1.125, "2026-12-31")) as rate:
        yield rate


def test_watch_is_private_and_never_part_of_wallet(client, session, monkeypatch, fx):
    home = client.get("/").text
    assert 'id="watchHolding"' not in home
    assert 'Set up watch-only' in home
    assert '>Watch-only</span>' not in home
    assert '/watch-only' not in home.split('id="accountSettings"')[1].split('</form>')[0]
    page = client.get("/watch-only").text
    assert 'id="watchHolding"' in page and 'test@example.com' not in page
    with patch("whenshouldubuybitcoin.data_fetcher.get_realtime_btc_price", return_value=(None, 65000)):
        before = client.get("/api/wallet/summary").json()
        assert before["total_btc"] == 0
        assert client.get(URL).json() is None
        assert client.put(URL, json=POSITION).is_success
        assert '>Watch-only</span>' in client.get("/").text
        assert client.get("/api/wallet/summary").json() == before
        assert not session.exec(select(DCATransaction)).all()
    other = User(email="other@example.org", password_hash="x")
    session.add(other)
    session.commit()
    with monkeypatch.context() as m:
        m.setitem(client.app.dependency_overrides, get_current_user, lambda: other)
        assert client.get(URL).json() is None
        assert client.delete(URL).is_success
    with patch("dca_service.api.stats_api._fetch_binance_realtime_price",
               return_value={"price": 65000, "updated_at": "2027-01-01T00:00:00Z", "stale_fallback": False}) as ticker:
        result = client.get(URL).json()
        ticker.assert_called_once_with("BTCEUR")
        assert result["value"] == 6500
        assert result["pnl"] == 1500
        assert result["percent"] == 30
        assert result["average"] == 50000

        assert client.put(URL, json=dict(POSITION, currency="USD", cost=8000)).is_success
        usd = client.get(URL).json()
        assert usd["pnl"] == -1500
        assert usd["average"] == 80000 and "fx_date" not in usd
        ticker.assert_called_with("BTCUSDC")
        fx.assert_not_called()
    assert client.delete(URL).status_code == 204
    assert client.get(URL).json() is None


@pytest.mark.parametrize("change", [{"currency": "GBP"}, {"cost": 0}, {"btc": -1},
                                    {"btc": 0.000000001}, {"cost": 5.555}, {"btc": True}])
def test_watch_validation(client, change):
    assert client.put(URL, json=POSITION | change).status_code == 422


def test_watch_price_failure_keeps_inputs_without_live_pnl(client):
    assert client.put(URL, json=POSITION).is_success
    for quote in [HTTPException(503, "internal"), {"price": 1, "stale_fallback": True}]:
        with patch("dca_service.api.stats_api._fetch_binance_realtime_price", side_effect=[quote]):
            assert client.get(URL).json() == dict(POSITION, average=50000, display_currency="EUR", display_cost=5000)


def test_currency_selector_reserves_its_own_width(client):
    # The amount may shrink, never the currency code or its dropdown arrow.
    html = client.get("/watch-only").text
    assert '#watchCurrency { flex: 0 0 7rem;' in html
    assert 'id="watchCurrency" class="form-select"' in html


def test_watch_requires_login(client, monkeypatch):
    with monkeypatch.context() as m:
        m.delitem(client.app.dependency_overrides, get_current_user)
        for method, url in [('GET', '/watch-only'), ('GET', URL), ('PUT', URL), ('DELETE', URL)]:
            response = client.request(method, url, json=POSITION, follow_redirects=False)
            assert response.status_code in (302, 303, 307, 401)


def test_watch_euro_pnl_survives_missing_fx(client, fx):
    fx.side_effect = fx_rates.FxUnavailable("internal")
    assert client.put(URL, json=POSITION).is_success
    quote = {"price": 65000, "updated_at": "2027-01-01T00:00:00Z", "stale_fallback": False}
    with patch("dca_service.api.stats_api._fetch_binance_realtime_price", return_value=quote):
        result = client.get(URL).json()
    assert result["average"] == 50000 and result["pnl"] == 1500
    fx.assert_not_called()


def test_display_switch_and_price_comparison(client):
    page = client.get("/watch-only").text
    assert 'id="watchDisplay"' in page
    assert page.index('id="watchPrice"') < page.index('id="watchAverage"') < page.index('id="watchCost"')


def test_usd_view_uses_usd_ticker_and_refreshed_cost_without_editing(client, fx):
    fx.side_effect = [fx_rates.FxRate(1.1, "2026-12-30"), fx_rates.FxRate(1.2, "2026-12-31")]
    assert client.put(URL, json=POSITION).is_success
    quote = {"price": 66000, "updated_at": "2027-01-01T00:00:00Z", "stale_fallback": False}
    usd = URL + "?display_currency=USD&refresh_fx=true"
    with patch("dca_service.api.stats_api._fetch_binance_realtime_price", return_value=quote) as ticker:
        first = client.get(usd).json()
        ticker.assert_called_once_with("BTCUSDC")
        assert first["average"] == 55000 and first["price"] == 66000
        assert first["value"] == 6600 and first["pnl"] == 1100 and first["percent"] == 20
        assert first["currency"] == "EUR" and first["cost"] == 5000
        assert first["display_currency"] == "USD" and first["display_cost"] == 5500
        assert client.get(URL + "?display_currency=USD").json() == first
        fx.assert_called_once()
        second = client.get(usd).json()
        assert second["average"] == 60000 and second["fx_date"] == "2026-12-31"
        assert client.get(URL + "?display_currency=EUR").json()["average"] == 50000
        ticker.assert_called_with("BTCEUR")


def test_euro_view_of_usd_position_and_fx_outage(client, fx):
    assert client.put(URL, json=dict(POSITION, currency="USD", cost=5625)).is_success
    quote = {"price": 65000, "updated_at": "2027-01-01T00:00:00Z", "stale_fallback": False}
    eur = URL + "?display_currency=EUR&refresh_fx=true"
    with patch("dca_service.api.stats_api._fetch_binance_realtime_price", return_value=quote):
        result = client.get(eur).json()
        assert result["average"] == 50000 and result["pnl"] == 1500
        fx.side_effect = fx_rates.FxUnavailable("internal")
        unavailable = client.get(eur).json()
        assert unavailable["price"] == 65000 and unavailable["value"] == 6500
        assert "average" not in unavailable and "pnl" not in unavailable
        assert unavailable["cost"] == 5625 and unavailable["currency"] == "USD"
        assert client.get(URL + "?display_currency=GBP").status_code == 422


def test_watch_fx_caption_only_shows_source_and_date(client):
    script = client.get("/static/watch_only.js").text
    assert "? 'ECB · ' + data.fx_date" in script
    assert 'converted at the ECB rate' not in script
