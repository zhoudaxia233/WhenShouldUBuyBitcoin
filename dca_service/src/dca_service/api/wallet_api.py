"""
Wallet management API endpoints.
Handles cold wallet balance tracking and Binance hot wallet information.
"""
import json
import re
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlmodel import Session
from typing import Optional

from dca_service.database import get_session
from dca_service.models import GlobalSettings, BinanceCredentials, User
from dca_service.api.schemas import (
    ColdWalletBalanceUpdate,
    ColdWalletKeys,
    EtpHoldingRead,
    VenueBalanceRead,
    VenueBalanceUpdate,
    WalletSummary,
)
from dca_service.services import etp_holdings, euro_portfolio, external_buys, fx_rates
from dca_service.services.binance_client import BinanceClient
from dca_service.services.security import decrypt_text, encrypt_text
from dca_service.core.logging import logger
from sqlmodel import select
from dca_service.auth.dependencies import get_current_admin_user, get_current_user, get_session_or_read_token_user

router = APIRouter(prefix="/wallet", tags=["wallet"])


def _usd_per(currency: str, day) -> float:
    """USD per unit of a buy's currency: stablecoins 1, euros the ECB rate of the buy's day."""
    if currency == "USD":
        return 1.0
    if currency == "EUR":
        return fx_rates.eur_usd_rate(day).rate
    raise ValueError(f"No USD rate for {currency}")

# The browser checks a pasted key fully; here the point is that a private key
# (xprv, zprv, ...) can never reach the database.
_EXTENDED_PUBLIC_KEY = re.compile(r"[xz]pub[1-9A-HJ-NP-Za-km-z]{107}")


def _get_binance_client(session: Session) -> Optional[BinanceClient]:
    """
    Create authenticated Binance client from stored credentials.
    Prefers READ_ONLY credentials, falls back to TRADING if needed.
    
    Returns:
        BinanceClient instance or None if credentials not configured
    """
    # Try READ_ONLY credentials first
    creds = session.exec(
        select(BinanceCredentials).where(BinanceCredentials.credential_type == "READ_ONLY")
    ).first()
    
    # Fallback to TRADING credentials if READ_ONLY not found
    if not creds:
        creds = session.exec(
            select(BinanceCredentials).where(BinanceCredentials.credential_type == "TRADING")
        ).first()
    
    if not creds:
        logger.debug("No Binance credentials configured")
        return None
    
    try:
        api_key = decrypt_text(creds.api_key_encrypted)
        api_secret = decrypt_text(creds.api_secret_encrypted)
        return BinanceClient(api_key, api_secret)
    except Exception as e:
        logger.error(f"Failed to decrypt Binance credentials: {e}")
        return None


def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    # SQLite drops the timezone; the value was written as UTC.
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


async def fetch_wallet_summary(session: Session, *, include_euro=False):
    """
    Fetch comprehensive wallet information.
    Reusable function for both API and internal services.
    """
    # Get cold wallet balance from singleton settings
    settings = session.get(GlobalSettings, 1)
    if not settings:
        # Initialize if doesn't exist (shouldn't happen with proper migration)
        logger.warning("GlobalSettings not found, initializing")
        settings = GlobalSettings(id=1, cold_wallet_balance=0.0)
        session.add(settings)
        session.commit()
    
    cold_wallet_balance = settings.cold_wallet_balance
    cold_wallet_updated_at = _as_utc(settings.updated_at)
    
    # Initialize hot wallet values
    hot_wallet_balance = 0.0
    hot_wallet_avg_price = 0.0
    binance_bought_btc = 0.0
    binance_bought_cost = 0.0
    binance_cost_known = True  # False when Binance is set up but its cost basis could not be read
    current_price = 0.0
    
    buys = []
    funding = []
    history_known = True
    # Try to get Binance data
    client = _get_binance_client(session)
    if client:
        history_known = False
        binance_cost_known = False
        try:
            # Fetch balances
            balances = await client.get_spot_balances(["BTC"])
            hot_wallet_balance = balances.get("BTC", 0.0)
            
            # Fetch current price
            current_price = await client.get_current_price("BTCUSDC")
            
            # Cost basis of every Binance BTC buy, in USD
            buys = await client.get_btc_buys()
            history_known = True
            if include_euro and any(b.get("kind") == "BTCUSDC" or b.get("source_asset") == "USDC" for b in buys):
                try:
                    funding = await client.euro_funding(min(b["time"] for b in buys))
                except Exception:
                    logger.warning("Could not load USDC funding, using reference rates")
            binance_bought_btc = sum(b["btc"] for b in buys)
            binance_bought_cost = sum(b["quote_amount"] * _usd_per(b["currency"], b["day"]) for b in buys)
            hot_wallet_avg_price = binance_bought_cost / binance_bought_btc if binance_bought_btc > 0 else 0.0
            binance_cost_known = True
            
            await client.close()
        except Exception as e:
            logger.error(f"Error fetching Binance data: {e}")
            if client:
                await client.close()
    else:
        # Fallback: try to get current price from data_fetcher if Binance not configured
        try:
            from whenshouldubuybitcoin.data_fetcher import get_realtime_btc_price
            _, current_price = get_realtime_btc_price()
        except Exception as e:
            logger.warning(f"Could not fetch BTC price from fallback source: {e}")
            current_price = 0.0
    
    # BTC on other exchanges (set by hand) and buys entered by hand. An exchange
    # emptied by a withdrawal stays listed while it has buys, so its row says
    # it is empty instead of vanishing.
    external = external_buys.all_trades(session)
    venues_with_buys = {t.venue for t in external}
    venue_balances = [
        VenueBalanceRead(venue=b.venue, btc=b.btc, updated_at=_as_utc(b.updated_at))
        for b in external_buys.venue_balances(session)
        if b.btc > 0 or b.venue in venues_with_buys
    ]
    venue_btc = sum(b.btc for b in venue_balances)
    external_btc = sum(t.btc_amount for t in external)
    external_cost = sum(t.quote_amount * t.fx_rate_usd for t in external)
    # Bitcoin ETP shares held with a broker, as the bitcoin behind them today
    etp = etp_holdings.positions(session)
    etp_btc = sum(p.btc for p in etp)
    etp_cost = sum(p.cost_usd for p in etp)
    bought_btc = binance_bought_btc + external_btc + etp_btc
    total_btc = cold_wallet_balance + hot_wallet_balance + venue_btc + etp_btc
    # Spread the cost over the BTC held, so fees lost on withdrawals count. More
    # held than bought means coins without a recorded cost: use the BTC bought.
    avg_counts_fees = 0 < total_btc <= bought_btc + 1e-8  # a satoshi of float slack
    cost_btc = total_btc if avg_counts_fees else bought_btc
    avg_buy_price = (
        (binance_bought_cost + external_cost + etp_cost) / cost_btc
        if cost_btc > 0 and binance_cost_known
        else 0.0
    )

    # Calculate totals
    cold_wallet_value = cold_wallet_balance * current_price
    hot_wallet_value = hot_wallet_balance * current_price
    total_value = total_btc * current_price
    
    summary = WalletSummary(
        cold_wallet_balance=cold_wallet_balance,
        hot_wallet_balance=hot_wallet_balance,
        hot_wallet_avg_price=hot_wallet_avg_price,
        total_btc=total_btc,
        current_price=current_price,
        cold_wallet_value_usd=cold_wallet_value,
        hot_wallet_value_usd=hot_wallet_value,
        total_value_usd=total_value,
        venue_balances=venue_balances,
        etp_holdings=[
            EtpHoldingRead(
                product=p.etp.key, name=p.etp.name, isin=p.etp.isin, shares=p.shares, btc=p.btc
            )
            for p in etp
        ],
        avg_buy_price=avg_buy_price,
        avg_buy_price_counts_fees=avg_counts_fees and avg_buy_price > 0,
        external_buy_count=len(external),
        cold_wallet_source=settings.cold_wallet_source,
        cold_wallet_updated_at=cold_wallet_updated_at,
    )


    if not include_euro:
        return summary
    euro = None
    if history_known:
        try:
            euro = await euro_portfolio.overview(session, buys, external, etp, funding)
            euro["unpriced"] = total_btc > bought_btc + 1e-8
        except Exception:
            logger.warning("Euro performance unavailable")
    return {**summary.model_dump(), "euro": euro}


@router.get("/overview")
async def wallet_overview(session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    return await fetch_wallet_summary(session, include_euro=user.funding_currency == "EUR")


@router.get("/summary", response_model=WalletSummary)
async def get_wallet_summary(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_session_or_read_token_user),
):
    """
    Get comprehensive wallet information including:
    - Cold wallet balance (from database)
    - Hot wallet balance (from Binance)
    - Average buy price (calculated from Binance trade history)
    - Current BTC price
    - USD values for all holdings

    Also readable with the read-only API token (see read_token_api).
    """
    return await fetch_wallet_summary(session)


@router.post("/cold-balance", response_model=WalletSummary)
async def update_cold_wallet_balance(
    update: ColdWalletBalanceUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """
    Update the cold wallet balance.
    This directly sets the total BTC amount in cold storage.
    
    Returns the updated wallet summary.
    """
    settings = session.get(GlobalSettings, 1)
    if not settings:
        # Initialize if doesn't exist
        settings = GlobalSettings(id=1, cold_wallet_balance=0.0)
        session.add(settings)
    
    # Update balance
    settings.cold_wallet_balance = update.balance
    settings.cold_wallet_source = update.source
    settings.updated_at = datetime.now(timezone.utc)
    session.add(settings)
    session.commit()
    session.refresh(settings)
    
    logger.info(f"Cold wallet balance updated to {update.balance} BTC (source: {update.source or 'unknown'})")
    
    # Return updated summary
    return await fetch_wallet_summary(session)


@router.get("/cold-keys", response_model=ColdWalletKeys)
def get_cold_wallet_keys(
    response: Response,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_admin_user),
):
    """The saved public keys, for the browser that reads their balance."""
    response.headers["Cache-Control"] = "no-store"
    settings = session.get(GlobalSettings, 1)
    if not settings or not settings.cold_wallet_keys_encrypted:
        return ColdWalletKeys(keys=[])
    try:
        return ColdWalletKeys(keys=json.loads(decrypt_text(settings.cold_wallet_keys_encrypted)))
    except Exception as e:
        logger.error(f"Failed to decrypt cold wallet keys: {type(e).__name__}")
        return ColdWalletKeys(keys=[])


@router.put("/cold-keys", response_model=ColdWalletKeys)
def update_cold_wallet_keys(
    update: ColdWalletKeys,
    response: Response,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_admin_user),
):
    """Replace the saved public keys. The balance and its time stay as they are."""
    response.headers["Cache-Control"] = "no-store"
    if not all(_EXTENDED_PUBLIC_KEY.fullmatch(key) for key in update.keys):
        # A fixed message: the refused text may be a private key.
        raise HTTPException(status_code=422, detail="Only xpub and zpub keys can be saved.")
    settings = session.get(GlobalSettings, 1)
    if not settings:
        settings = GlobalSettings(id=1, cold_wallet_balance=0.0)
    settings.cold_wallet_keys_encrypted = encrypt_text(json.dumps(update.keys)) if update.keys else None
    session.add(settings)
    session.commit()
    logger.info(f"Cold wallet keys updated ({len(update.keys)} saved)")
    return update


@router.put("/venue-balances/{venue}", response_model=WalletSummary)
async def update_venue_balance(
    venue: str,
    update: VenueBalanceUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """
    Set the BTC held on another exchange (Kraken Pro, Bitvavo, ...), like cold storage.

    Returns the updated wallet summary.
    """
    venue = venue.strip()
    if not venue or venue.lower() == "binance":
        raise HTTPException(status_code=422, detail="Binance balance is read from Binance directly.")
    external_buys.set_venue_balance(session, venue, update.btc)
    logger.info(f"{venue} balance updated to {update.btc} BTC")
    return await fetch_wallet_summary(session)

