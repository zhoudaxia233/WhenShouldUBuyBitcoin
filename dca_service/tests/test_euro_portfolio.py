from datetime import date, datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest

from dca_service.models import User

DAY = date(2025, 1, 11)


def test_currency_is_personal(client, session, test_user):
    other = User(email="other@example.org", password_hash="x")
    session.add(other)
    session.commit()
    assert test_user.funding_currency == "EUR"
    assert 'id="euroPortfolio"' in client.get("/").text
    assert client.put("/api/auth/funding-currency", json={"currency": "BTC"}).status_code == 422
    assert client.put("/api/auth/funding-currency", json={"currency": "USD"}).is_success
    session.expire_all()
    assert test_user.funding_currency == "USD"
    assert other.funding_currency == "EUR"
    assert 'id="euroPortfolio"' not in client.get("/").text


def test_rate_windows():
    from dca_service.services.euro_portfolio import rate_for

    rates = {DAY + timedelta(days=n): r for n, r in [(-1, 1.1), (2, 1.3), (4, 1.5)]}
    assert rate_for(DAY, rates) == pytest.approx(1.2)
    assert rate_for(DAY, {DAY: 1, **rates}) == 1
    assert rate_for(DAY - timedelta(days=7), rates) == 1.1
    assert rate_for(DAY - timedelta(days=9), rates) is None


def test_partial_conversion_and_card_fee(client):
    now = datetime.now(timezone.utc).date()
    moment = datetime(2025, 1, 11, tzinfo=timezone.utc)
    api = AsyncMock()
    api.get_spot_balances.return_value = {"BTC": 0.02}
    api.get_current_price.return_value = 90000
    api.get_btc_buys.return_value = [
        dict(
            day=DAY,
            time=moment,
            kind="BTCUSDC",
            currency="USD",
            quote_amount=1100,
            btc=0.01,
        ),
        dict(
            day=DAY,
            time=moment,
            kind="CARD",
            currency="EUR",
            quote_amount=1000,
            btc=0.01,
            fee_amount=10,
            fee_asset="EUR",
        ),
    ]
    api.euro_funding.return_value = [
        (moment, 550, 490),
        (moment + timedelta(days=1), 550, 450),
    ]
    with (
        patch("dca_service.api.wallet_api._get_binance_client", return_value=api),
        patch(
            "dca_service.services.euro_portfolio.reference_rates",
            return_value={DAY: 1.1, now: 1.0},
        ),
    ):
        result = client.get("/api/wallet/overview").json()["euro"]
    assert result["invested"] == pytest.approx(1990)
    assert result["usd"] == pytest.approx(2200)
    assert result["rate"] == 1
    assert result["estimated_buys"] == 1


def test_conversion_windows_and_spot_fees():
    import asyncio
    from dca_service.services.binance_client import BinanceClient

    async def check():
        client = BinanceClient("example", "secret")
        client.get_all_btc_trades = AsyncMock(
            side_effect=[
                [
                    dict(
                        qty="100",
                        quoteQty="111",
                        isBuyer=False,
                        commissionAsset="USDC",
                        commission="1",
                        time=1700000000000,
                    )
                ],
                ValueError(),
            ]
        )
        calls = []

        async def request(method, endpoint, params, signed):
            assert signed and endpoint == "/sapi/v1/convert/tradeFlow"
            assert params["endTime"] - params["startTime"] < 30 * 86400000
            calls.append(params)
            return {
                "list": [
                    dict(
                        orderStatus="SUCCESS",
                        fromAsset="EUR",
                        toAsset="USDC",
                        createTime=params["startTime"],
                        fromAmount="90",
                        toAmount="100",
                    )
                ]
            }

        client._request = request
        try:
            lots = await client.euro_funding(
                datetime.now(timezone.utc) - timedelta(days=31)
            )
            assert len(calls) >= 2
            assert lots[0][1:] == (110, 100)
            assert lots[1][1:] == (100, 90)
        finally:
            await client.close()

    asyncio.run(check())


def test_cache_keeps_real_observations(session):
    import asyncio
    from dca_service.services.euro_portfolio import reference_rates

    with patch("httpx.AsyncClient.get") as get:
        from unittest.mock import Mock

        get.return_value = Mock()
        get.return_value.json.return_value = {"rates": {"2025-01-10": {"USD": 1.15}}}
        day = date(2025, 1, 10)
        assert asyncio.run(reference_rates(session, {day}, day))[day] == 1.15
        assert asyncio.run(reference_rates(session, {day}, day))[day] == 1.15
        assert get.call_count == 1


def test_migrate_existing_users(tmp_path, monkeypatch):
    from dca_service import database
    from sqlmodel import create_engine

    engine = create_engine(f"sqlite:///{tmp_path}/old.db")
    monkeypatch.setattr(database, "engine", engine)
    with engine.begin() as db:
        db.exec_driver_sql(
            "CREATE TABLE users (id INTEGER PRIMARY KEY, session_version INTEGER)"
        )
        db.exec_driver_sql("INSERT INTO users VALUES (1, 3)")
    database._migrate_users_table()
    database._migrate_users_table()
    with engine.connect() as db:
        assert tuple(db.exec_driver_sql("SELECT * FROM users").first()) == (1, 3, "EUR")


def test_missing_rate_does_not_drop_a_buy():
    from dca_service.services.euro_portfolio import calculate

    buy = dict(
        day=DAY,
        time=datetime(2025, 1, 11),
        kind="BTCUSDC",
        currency="USD",
        quote_amount=500,
    )
    today = DAY + timedelta(days=10)
    result = calculate([buy], [], [], [], {today: 1.1}, today)
    assert result["missing"] == 1
    assert result["invested"] is None


def test_direct_euros_and_known_fees_do_not_need_historical_rate():
    from dca_service.services.euro_portfolio import calculate
    from dca_service.models import ExternalTrade

    trade = ExternalTrade(
        venue="Kraken",
        quote_currency="EUR",
        quote_amount=998,
        fee_amount=2,
        fee_currency="EUR",
        fee_usd=2.4,
        fx_rate_usd=1.2,
        btc_amount=0.02,
    )
    result = calculate([], [trade], [], [], {}, DAY)
    assert result["invested"] == 1000
    assert result["usd"] == pytest.approx(1200)
    assert result["rate"] is None


def test_dollar_account_skips_funding(client, test_user, session):
    test_user.funding_currency = "USD"
    session.commit()
    api = AsyncMock()
    api.get_spot_balances.return_value = {"BTC": 0.01}
    api.get_current_price.return_value = 90000
    api.get_btc_buys.return_value = [
        dict(kind="BTCUSDC", btc=0.01, day=DAY, currency="USD", quote_amount=850)
    ]
    with patch("dca_service.api.wallet_api._get_binance_client", return_value=api):
        data = client.get("/api/wallet/overview").json()
    api.euro_funding.assert_not_called()
    assert "euro" not in data
    assert data["avg_buy_price"] == pytest.approx(85000)


def test_funding_is_secondary_to_usd(client, test_user, session):
    page = client.get("/").text
    assert "Funding currency" in page and "Dashboard stays in USD" in page
    assert '<details id="euroPortfolio"' in page and "Invested in EUR" in page
    assert 'data-reserve-readout' in page and 'data-eur-total' in page
    assert 'Investment currency' not in page
    test_user.funding_currency = "USD"
    session.commit()
    page = client.get("/").text
    assert 'data-reserve-readout' in page and 'data-eur-total' not in page


def test_account_modal_is_shared_by_both_triggers(client):
    for path in ("/", "/strategy", "/settings/api-token"):
        html = client.get(path).text
        assert html.count('data-bs-target="#accountSettings"') == 2
        assert html.count('id="accountSettings"') == 1
        assert 'aria-labelledby="accountTitle"' in html
        assert 'modal-dialog-centered modal-dialog-scrollable' in html
        assert '<form class="modal-content" id="accountForm">' in html
        assert '<label for="fundingCurrency"' in html
        assert 'name="email"' not in html.split('id="accountForm">')[1].split('</form>')[0]
        assert 'class="account-currency"' not in html
