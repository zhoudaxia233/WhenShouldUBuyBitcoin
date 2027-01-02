from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

class DCATransaction(SQLModel, table=True):
    __tablename__ = "dca_transactions"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    status: str  # SUCCESS, FAILED, SKIPPED
    
    # Legacy fields (keep for backwards compatibility)
    fiat_amount: float = Field(alias="amount_usd")
    btc_amount: Optional[float] = Field(default=None, alias="amount_btc")
    price: float
    ahr999: float = Field(alias="ahr999_value")
    notes: Optional[str] = Field(default=None, alias="note")
    
    # New fields for Binance integration (Phase 6)
    # Intent fields - what we wanted to execute
    intended_amount_usd: Optional[float] = None
    
    # Execution fields - what actually happened (for future Binance fills)
    executed_amount_usd: Optional[float] = None
    executed_amount_btc: Optional[float] = None
    avg_execution_price_usd: Optional[float] = None
    
    # Fee fields (for future Binance trading)
    fee_amount: Optional[float] = None
    fee_asset: Optional[str] = None
    
    # Source field - where the transaction came from
    source: Optional[str] = Field(default="SIMULATED")  # SIMULATED, BINANCE, LEDGER
    
    # Binance order ID (for LIVE trades executed by the bot)
    binance_order_id: Optional[int] = None  # Binance order ID to match trades
    
    # New fields for Incremental Sync (Phase 7)
    binance_trade_id: Optional[int] = Field(default=None, sa_column_kwargs={"unique": True})  # Unique trade ID from Binance
    # Binance buys outside the BTCUSDC trade sync: "BTCEUR:<trade id>", "CARD:<order no>", "AUTO_INVEST:<id>"
    binance_ref: Optional[str] = Field(default=None, sa_column_kwargs={"unique": True})
    is_manual: bool = Field(default=False)  # True if imported from Binance history, False if created by DCA bot

    # Pydantic v2 config to allow population by alias
    model_config = {"populate_by_name": True}

class DCAStrategy(SQLModel, table=True):
    __tablename__ = "dca_strategy"

    id: Optional[int] = Field(default=None, primary_key=True)
    is_active: bool = Field(default=False)
    total_budget_usd: float
    enforce_monthly_cap: bool = Field(default=True)  # If True, enforce strict monthly budget limit with resets
    accumulated_savings: float = Field(default=0.0)  # Available savings (monthly budget or accumulated funds)
    last_monthly_inflow: Optional[datetime] = Field(default=None)  # When we last added budget to savings
    ahr999_multiplier_low: float  # Legacy field, kept for backward compatibility
    ahr999_multiplier_mid: float  # Legacy field, kept for backward compatibility
    ahr999_multiplier_high: float  # Legacy field, kept for backward compatibility
    
    # AHR999 Percentile Strategy multipliers (6 tiers)
    ahr999_multiplier_p10: Optional[float] = Field(default=None)  # Bottom 10% (EXTREME CHEAP)
    ahr999_multiplier_p25: Optional[float] = Field(default=None)  # 10-25% (Very Cheap)
    ahr999_multiplier_p50: Optional[float] = Field(default=None)  # 25-50% (Cheap)
    ahr999_multiplier_p75: Optional[float] = Field(default=None)  # 50-75% (Fair)
    ahr999_multiplier_p90: Optional[float] = Field(default=None)  # 75-90% (Expensive)
    ahr999_multiplier_p100: Optional[float] = Field(default=None)  # Top 10% (VERY EXPENSIVE)
    
    # AHR999 Fixed Range Strategy multipliers (8 ranges)
    ahr999_multiplier_r045: Optional[float] = Field(default=None)  # 0 - 0.45 (EXTREMELY CHEAP)
    ahr999_multiplier_r050: Optional[float] = Field(default=None)  # 0.45 - 0.5 (Very Cheap)
    ahr999_multiplier_r060: Optional[float] = Field(default=None)  # 0.5 - 0.6 (Cheap)
    ahr999_multiplier_r070: Optional[float] = Field(default=None)  # 0.6 - 0.7 (Fair)
    ahr999_multiplier_r080: Optional[float] = Field(default=None)  # 0.7 - 0.8 (Getting Expensive)
    ahr999_multiplier_r090: Optional[float] = Field(default=None)  # 0.8 - 0.9 (Expensive)
    ahr999_multiplier_r100: Optional[float] = Field(default=None)  # 0.9 - 1.0 (Very Expensive)
    ahr999_multiplier_r999: Optional[float] = Field(default=None)  # > 1.0 (EXTREMELY EXPENSIVE)
    
    target_btc_amount: float = Field(default=1.0)
    execution_frequency: str = Field(default="daily") # "daily" or "weekly"
    execution_day_of_week: Optional[str] = Field(default=None) # "monday", "tuesday", etc. (only for weekly)
    execution_time_utc: str = Field(default="00:00") # "HH:MM"
    time_display_mode: str = Field(default="UTC")  # "UTC" or "LOCAL"
    
    # Strategy Configuration
    strategy_type: str = Field(default="legacy_band") # "legacy_band", "dynamic_ahr999", "ahr999_fixed_range", or "fixed_dca"
    fixed_dca_stop_price_usd: Optional[float] = Field(default=None)
    
    # Execution Mode (Phase 9: Execution Mode Plumbing)
    execution_mode: str = Field(default="DRY_RUN")  # "DRY_RUN" or "LIVE"
    
    # Dynamic Strategy Config (Nullable, used if strategy_type="dynamic_ahr999")
    dynamic_min_multiplier: Optional[float] = None
    dynamic_max_multiplier: Optional[float] = None
    dynamic_gamma: Optional[float] = None
    dynamic_a_low: Optional[float] = None
    dynamic_a_high: Optional[float] = None
    dynamic_enable_drawdown_boost: Optional[bool] = None

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class BinanceCredentials(SQLModel, table=True):
    __tablename__ = "binance_credentials"
    
    id: int | None = Field(default=None, primary_key=True)
    credential_type: str = Field(default="READ_ONLY", index=True)  # "READ_ONLY" or "TRADING"
    api_key_encrypted: str
    api_secret_encrypted: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))



class GlobalSettings(SQLModel, table=True):
    """
    Application-wide settings stored as a singleton record.
    Always uses id=1 to ensure single instance.
    """
    __tablename__ = "global_settings"
    
    id: int = Field(default=1, primary_key=True)
    cold_wallet_balance: float = Field(default=0.0)  # Current BTC in cold storage
    # Where that balance came from: "public_key" (synced from the keys below) or
    # "manual". None for balances saved before this was recorded.
    cold_wallet_source: Optional[str] = Field(default=None)
    # JSON list of xpub/zpub keys, encrypted like the Binance credentials.
    cold_wallet_keys_encrypted: Optional[str] = Field(default=None)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ExternalTrade(SQLModel, table=True):
    """
    A BTC buy made on another exchange (Kraken Pro, Bitvavo, ...) and entered by hand.

    Kept out of dca_transactions on purpose: the Binance re-sync deletes that whole
    table, and the DCA engine counts its rows against the monthly budget.
    """
    __tablename__ = "external_trades"
    __table_args__ = (UniqueConstraint("venue", "venue_trade_id"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    venue: str = Field(index=True)
    venue_trade_id: Optional[str] = None  # Exchange reference, used to block duplicates
    timestamp: datetime  # UTC

    quote_currency: str  # EUR, USD or USDC
    quote_amount: float  # Paid, excluding fee
    btc_amount: float
    fee_amount: float = Field(default=0.0)
    fee_currency: str = Field(default="EUR")  # EUR, USD, USDC or BTC

    # Fixed when the buy is saved so stats stay reproducible
    fx_rate_usd: float = Field(default=1.0)  # USD per 1 unit of quote_currency
    fx_date: Optional[str] = None  # ECB reference date used, YYYY-MM-DD
    fee_usd: float = Field(default=0.0)
    ahr999: Optional[float] = None

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class VenueBalance(SQLModel, table=True):
    """BTC the owner says is still held on an external exchange, set by hand like cold storage."""
    __tablename__ = "venue_balances"

    venue: str = Field(primary_key=True)
    btc: float = Field(default=0.0)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class EtpHolding(SQLModel, table=True):
    """
    Shares of a bitcoin ETP (IB1T) held with a broker, entered by hand.

    The bitcoin behind them is worked out when read (services/etp_holdings.py),
    because each day's fee takes a little off every share.
    """
    __tablename__ = "etp_holdings"

    product: str = Field(primary_key=True)  # IB1T
    shares: float
    avg_price_eur: float  # Per share, as the broker shows it
    fee_percent: float  # Yearly fee (TER) until the first change, e.g. 0.15
    # JSON [{"date": "YYYY-MM-DD", "fee_percent": 0.25}]: the fee from each day on.
    # NULL follows the issuer's schedule in services/etp_holdings.py.
    fee_changes: Optional[str] = None

    # Fixed when saved so stats stay reproducible
    fx_rate_usd: float = Field(default=1.0)  # USD per 1 EUR
    fx_date: Optional[str] = None  # ECB reference date used, YYYY-MM-DD

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class EmailSettings(SQLModel, table=True):
    """
    Email SMTP configuration with encrypted password storage.
    Similar to BinanceCredentials pattern.
    """
    __tablename__ = "email_settings"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    is_enabled: bool = Field(default=False)
    smtp_host: str
    smtp_port: int = Field(default=587)
    smtp_user: str
    smtp_password_encrypted: str  # Encrypted password
    email_from: str
    email_to: str
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class EuroReference(SQLModel, table=True):
    day: str = Field(primary_key=True)
    usd: float


class User(SQLModel, table=True):
    """
    User model for authentication.
    Stores hashed passwords, never plaintext.
    """
    __tablename__ = "users"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(unique=True, index=True)
    password_hash: str  # Bcrypt hashed password
    is_active: bool = Field(default=True)
    is_admin: bool = Field(default=False)
    funding_currency: str = Field(default="EUR")
    # Stored in the session cookie at login; bumping it revokes every copy of that cookie.
    session_version: int = Field(default=0)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ReadToken(SQLModel, table=True):
    """
    Lets another program read GET /api/wallet/summary without a browser login.
    Only the SHA-256 of the token is stored; the token is shown once on creation.
    """
    __tablename__ = "read_tokens"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    token_hash: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class WatchHolding(SQLModel, table=True):
    """Private reference position, deliberately separate from wallet balances and trades."""
    __tablename__ = "watch_holdings"

    user_id: int = Field(primary_key=True, foreign_key="users.id")
    currency: str
    cents: int
    sats: int
