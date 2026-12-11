"""
Binance BTC buys that the BTCUSDC trade sync misses (other pairs, card
purchases, Auto-Invest) are stored in the buy history too, once each.

They never count against the DCA budget. Auto-Invest is a schedule the owner
set on Binance, so it counts with the scheduled buys; the rest are their own.
"""
import asyncio
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import create_engine, text
from sqlmodel import select

from dca_service.models import DCATransaction
from dca_service.services import fx_rates
from dca_service.services.fx_rates import FxRate, FxUnavailable
from dca_service.services.sync_service import TradeSyncService

NOV_3 = datetime(2025, 11, 3, 8, 9, tzinfo=timezone.utc)
FEB_5 = datetime(2026, 2, 5, 13, 55, tzinfo=timezone.utc)
JAN_7 = datetime(2025, 1, 7, 19, 10, tzinfo=timezone.utc)

BUYS = [
    {"kind": "BTCUSDC", "ref": "BTCUSDC:1", "time": JAN_7, "day": JAN_7.date(),
     "btc": 0.001, "quote_amount": 90.0, "currency": "USD", "fee_amount": 0.000001, "fee_asset": "BTC"},
    {"kind": "BTCEUR", "ref": "BTCEUR:77", "time": NOV_3, "day": NOV_3.date(),
     "btc": 0.00261, "quote_amount": 243.5, "currency": "EUR", "fee_amount": 0.00000248, "fee_asset": "BTC"},
    {"kind": "CARD", "ref": "CARD:abc", "time": JAN_7, "day": JAN_7.date(),
     "btc": 0.00515356, "quote_amount": 500.0, "currency": "EUR", "fee_amount": 10.0, "fee_asset": "EUR"},
    {"kind": "AUTO_INVEST", "ref": "AUTO_INVEST:9", "time": FEB_5, "day": FEB_5.date(),
     "btc": 0.00027878, "quote_amount": 20.0, "currency": "USD", "fee_amount": 0.0, "fee_asset": "USDC"},
]


@pytest.fixture(autouse=True)
def eur_rates(monkeypatch):
    rates = {date(2025, 11, 3): 1.1514, date(2025, 1, 7): 1.0393}
    monkeypatch.setattr(fx_rates, "eur_usd_rate", lambda day: FxRate(rate=rates[day], date=day.isoformat()))


def _sync(session, buys):
    service = TradeSyncService(session)
    binance = AsyncMock()
    binance.get_btc_buys.return_value = buys
    with patch.object(service, "_get_client", return_value=binance):
        return asyncio.run(service.sync_other_buys())


def _rows(session):
    return {tx.binance_ref: tx for tx in session.exec(select(DCATransaction)).all()}


def test_other_buys_are_stored_once_in_usd(session):
    assert _sync(session, BUYS) == 3
    assert _sync(session, BUYS) == 0

    rows = _rows(session)
    assert set(rows) == {"BTCEUR:77", "CARD:abc", "AUTO_INVEST:9"}  # BTCUSDC has its own sync

    eur = rows["BTCEUR:77"]
    assert eur.status == "SUCCESS"
    assert eur.timestamp.replace(tzinfo=timezone.utc) == NOV_3
    assert eur.executed_amount_usd == pytest.approx(243.5 * 1.1514)
    assert eur.fiat_amount == pytest.approx(243.5 * 1.1514)
    assert eur.executed_amount_btc == pytest.approx(0.00261)
    assert eur.avg_execution_price_usd == pytest.approx(243.5 * 1.1514 / 0.00261)
    assert (eur.fee_amount, eur.fee_asset) == (pytest.approx(0.00000248), "BTC")
    assert "BTCEUR" in eur.notes and "243.50 EUR" in eur.notes

    card = rows["CARD:abc"]
    assert card.executed_amount_usd == pytest.approx(500.0 * 1.0393)
    # The fee is inside the amount paid; shown in USD so the fee totals add up
    assert (card.fee_amount, card.fee_asset) == (pytest.approx(10.0 * 1.0393), "USD")


def test_none_count_against_the_budget_and_auto_invest_is_scheduled(session):
    from dca_service.api.stats_api import _classify_purchase_trigger

    _sync(session, BUYS)
    rows = _rows(session)

    assert all(tx.is_manual for tx in rows.values())
    assert _classify_purchase_trigger([rows["AUTO_INVEST:9"].source], [True]) == "DCA"
    assert _classify_purchase_trigger([rows["BTCEUR:77"].source], [True]) == "ACTIVE_BUY"
    assert _classify_purchase_trigger([rows["CARD:abc"].source], [True]) == "ACTIVE_BUY"


def test_a_buy_without_a_rate_waits_for_the_next_sync(session, monkeypatch):
    def no_rate(day):
        raise FxUnavailable("down")

    monkeypatch.setattr(fx_rates, "eur_usd_rate", no_rate)
    assert _sync(session, BUYS) == 1  # only the USD Auto-Invest buy
    monkeypatch.setattr(fx_rates, "eur_usd_rate", lambda day: FxRate(rate=1.1, date=day.isoformat()))
    assert _sync(session, BUYS) == 2


def test_trade_sync_also_brings_the_other_buys(session):
    service = TradeSyncService(session)
    binance = AsyncMock()
    binance._request.return_value = []  # no new BTCUSDC trades
    binance.get_btc_buys.return_value = BUYS
    with patch.object(service, "_get_client", return_value=binance):
        added = asyncio.run(service.sync_trades())

    assert added == 3
    assert len(_rows(session)) == 3


def test_migration_adds_the_reference_column(tmp_path, monkeypatch):
    from dca_service import database

    old_engine = create_engine(f"sqlite:///{tmp_path}/old.db")
    with old_engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE dca_transactions (id INTEGER PRIMARY KEY, timestamp DATETIME, status VARCHAR, "
            "fiat_amount REAL, btc_amount REAL, price REAL, ahr999 REAL, notes VARCHAR, "
            "intended_amount_usd REAL, executed_amount_usd REAL, executed_amount_btc REAL, "
            "avg_execution_price_usd REAL, fee_amount REAL, fee_asset TEXT, binance_order_id INTEGER, "
            "binance_trade_id INTEGER, source VARCHAR, is_manual BOOLEAN)"
        ))
    monkeypatch.setattr(database, "engine", old_engine)

    database._migrate_transaction_table()
    database._migrate_transaction_table()  # idempotent

    with old_engine.connect() as conn:
        columns = [r[1] for r in conn.execute(text("PRAGMA table_info(dca_transactions)"))]
    assert "binance_ref" in columns


def test_buy_list_labels_auto_invest_on_its_own(client, session):
    _sync(session, BUYS)

    rows = client.get("/api/transactions").json()
    by_note = {r["notes"]: r for r in rows}
    auto = next(r for n, r in by_note.items() if "Auto-Invest" in n)
    eur = next(r for n, r in by_note.items() if "BTCEUR" in n)
    assert auto["source"] == "AUTO-INVEST"
    assert eur["source"] == "MANUAL"
