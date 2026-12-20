"""Investment cost in euros. Keep observations, never interpolations, in SQLite."""

from collections import deque
from datetime import date, datetime, timedelta, timezone
from math import isfinite
from statistics import mean

import httpx
from sqlalchemy.dialects.sqlite import insert
from sqlmodel import select

from dca_service.models import EuroReference
from dca_service.services.fx_rates import FRANKFURTER_URL


def rate_for(day, rates):
    if day in rates:
        return rates[day]
    for radius in (3, 7):
        values = [
            rates[d]
            for offset in range(-radius, radius + 1)
            if (d := day + timedelta(days=offset)) in rates
        ]
        if values:
            return mean(values)
    return None


async def reference_rates(session, days, today):
    rates = {
        date.fromisoformat(r.day): r.usd for r in session.exec(select(EuroReference))
    }
    missing = [day for day in days | {today} if day not in rates]
    if not missing:
        return rates
    # A single range request also supplies neighbours for weekends and holidays.
    start = min(missing) - timedelta(days=7)
    if rates:
        # Avoid fetching years again just because weekends have no fixing.
        start = min(
            [today - timedelta(days=7)]
            + [
                d - timedelta(days=7)
                for d in missing
                if d <= min(rates) or d >= max(rates) or rate_for(d, rates) is None
            ]
        )
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.get(
                FRANKFURTER_URL.format(day=f"{start}..{today}"),
                params={"base": "EUR", "symbols": "USD"},
            )
            response.raise_for_status()
            fresh = {
                date.fromisoformat(k): float(v["USD"])
                for k, v in response.json()["rates"].items()
            }
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        return rates
    fresh = {
        d: v for d, v in fresh.items() if start <= d <= today and isfinite(v) and v > 0
    }
    if fresh:
        session.execute(
            insert(EuroReference).on_conflict_do_nothing(),
            [{"day": d.isoformat(), "usd": v} for d, v in fresh.items()],
        )
        session.commit()
        rates.update(fresh)
    return rates


def calculate(buys, external, positions, funding, rates, today):
    eur = sum(p.cost_eur for p in positions)
    usd = sum(p.cost_usd for p in positions)
    estimated = missing = 0
    for trade in external:
        rate = trade.fx_rate_usd
        usd += trade.quote_amount * trade.fx_rate_usd
        if trade.quote_currency == "EUR":
            eur += trade.quote_amount
        else:
            estimated += 1
            rate = rate_for(trade.timestamp.date(), rates)
            if not rate:
                missing += 1
                continue
            eur += trade.quote_amount / rate
        # A BTC fee already reduces holdings.
        if trade.fee_currency != "BTC":
            usd += trade.fee_usd
            if trade.fee_currency == "EUR":
                eur += trade.fee_amount
            elif trade.fee_amount:
                eur += trade.fee_usd / rate

    lots = deque()

    def spend(amount):
        cost = 0.0
        while amount > 0 and lots:
            balance, price = lots.popleft()
            used = min(balance, amount)
            cost += used * price
            amount -= used
            if balance > used:
                lots.appendleft((balance - used, price))
        return amount, cost

    events = [(t, 0, (qty, paid)) for t, qty, paid in funding]
    events.extend((b["time"], 1, b) for b in buys)
    for _, purchase, item in sorted(events, key=lambda e: e[:2]):
        if not purchase:
            qty, paid = item
            if qty > 0:
                lots.append((qty, paid / qty))
            else:
                spend(-qty)
            continue
        amount = item["quote_amount"]
        kind = item["kind"]
        if kind not in ("CARD", "AUTO_INVEST") and item.get("fee_asset") in (
            "EUR",
            "USDC",
            "USDT",
            "FDUSD",
            "USD",
        ):
            amount += item.get("fee_amount", 0)
        rate = rate_for(item["day"], rates)
        if item["currency"] == "EUR":
            eur += amount
            usd += amount * rate if rate else 0
            missing += int(not rate)
        else:
            usd += amount
            if kind == "BTCUSDC" or item.get("source_asset") == "USDC":
                amount, paid = spend(amount)
                eur += paid
            if amount > 1e-8:
                estimated += 1
                if rate:
                    eur += amount / rate
                else:
                    missing += 1
    latest = max((d for d in rates if 0 <= (today - d).days <= 7), default=None)
    return dict(
        invested=None if missing else eur,
        usd=None if missing else usd,
        rate=rates.get(latest),
        as_of=latest,
        missing=missing,
        estimated_buys=estimated,
    )


async def overview(session, buys, external, positions, funding):
    today = datetime.now(timezone.utc).date()
    days = {b["day"] for b in buys} | {
        t.timestamp.date() for t in external if t.quote_currency != "EUR"
    }
    rates = await reference_rates(session, days, today)
    return calculate(buys, external, positions, funding, rates, today)
