from sqlmodel import SQLModel, create_engine, Session, text
from .config import settings
from dca_service.core.logging import logger

# check_same_thread=False is needed for SQLite with FastAPI
engine = create_engine(
    settings.DATABASE_URL, 
    connect_args={"check_same_thread": False}
)

def _migrate_transaction_table():
    """
    Migrate existing dca_transactions table to add new columns if they don't exist.
    This ensures backward compatibility with existing databases.
    """
    try:
        with Session(engine) as session:
            # First check if table exists
            table_exists = session.exec(text("""
                SELECT name FROM sqlite_master 
                WHERE type='table' AND name='dca_transactions'
            """)).first()
            
            if not table_exists:
                # Table doesn't exist yet, SQLModel will create it with all columns
                # No migration needed
                return
            
            # Get all existing column names
            existing_columns = session.exec(text("""
                SELECT name FROM pragma_table_info('dca_transactions')
            """)).all()
            # Handle both tuple and string results from SQLModel
            # SQLModel returns Row objects which can be indexed or converted to tuple
            existing_column_names = set()
            for col in existing_columns:
                if isinstance(col, tuple) and len(col) > 0:
                    existing_column_names.add(col[0])
                elif hasattr(col, '__getitem__'):
                    existing_column_names.add(col[0])
                else:
                    existing_column_names.add(str(col))
            
            # Check and add source column
            if 'source' not in existing_column_names:
                logger.info("Adding 'source' column to dca_transactions table...")
                session.exec(text("""
                    ALTER TABLE dca_transactions 
                    ADD COLUMN source TEXT
                """))
                # Update existing rows to have SIMULATED as source
                session.exec(text("""
                    UPDATE dca_transactions 
                    SET source = 'SIMULATED' 
                    WHERE source IS NULL
                """))
            
            # Check and add fee_amount column
            if 'fee_amount' not in existing_column_names:
                logger.info("Adding 'fee_amount' column to dca_transactions table...")
                session.exec(text("""
                    ALTER TABLE dca_transactions 
                    ADD COLUMN fee_amount REAL
                """))
            
            # Check and add fee_asset column
            if 'fee_asset' not in existing_column_names:
                logger.info("Adding 'fee_asset' column to dca_transactions table...")
                session.exec(text("""
                    ALTER TABLE dca_transactions 
                    ADD COLUMN fee_asset TEXT
                """))
            
            # Check and add binance_order_id column
            if 'binance_order_id' not in existing_column_names:
                logger.info("Adding 'binance_order_id' column to dca_transactions table...")
                session.exec(text("""
                    ALTER TABLE dca_transactions 
                    ADD COLUMN binance_order_id INTEGER
                """))
            
            # Check and add binance_trade_id column (Phase 7)
            if 'binance_trade_id' not in existing_column_names:
                logger.info("Adding 'binance_trade_id' column to dca_transactions table...")
                session.exec(text("""
                    ALTER TABLE dca_transactions 
                    ADD COLUMN binance_trade_id INTEGER
                """))
                # Add unique index manually since SQLite ALTER TABLE doesn't support adding constraints easily
                try:
                    session.exec(text("""
                        CREATE UNIQUE INDEX idx_dca_transactions_binance_trade_id 
                        ON dca_transactions(binance_trade_id)
                        WHERE binance_trade_id IS NOT NULL
                    """))
                except Exception as e:
                    logger.warning(f"Could not create unique index for binance_trade_id: {e}")

            if 'binance_ref' not in existing_column_names:
                logger.info("Adding 'binance_ref' column to dca_transactions table...")
                session.exec(text("ALTER TABLE dca_transactions ADD COLUMN binance_ref VARCHAR"))
                session.exec(text("""
                    CREATE UNIQUE INDEX IF NOT EXISTS idx_dca_transactions_binance_ref
                    ON dca_transactions(binance_ref)
                    WHERE binance_ref IS NOT NULL
                """))

            # Check and add is_manual column (Phase 7)
            if 'is_manual' not in existing_column_names:
                logger.info("Adding 'is_manual' column to dca_transactions table...")
                session.exec(text("""
                    ALTER TABLE dca_transactions 
                    ADD COLUMN is_manual BOOLEAN DEFAULT 0
                """))
            
            session.commit()
            logger.info("Migration completed successfully")
    except Exception as e:
        # Log error and re-raise to ensure we know about the issue
        logger.error(f"Migration failed: {e}")
        import traceback
        traceback.print_exc()
        raise

def _migrate_strategy_table():
    """
    Migrate existing dca_strategy table to add new percentile multiplier columns if they don't exist.
    This ensures backward compatibility with existing databases.
    """
    try:
        with Session(engine) as session:
            # First check if table exists
            table_exists = session.exec(text("""
                SELECT name FROM sqlite_master 
                WHERE type='table' AND name='dca_strategy'
            """)).first()
            
            if not table_exists:
                # Table doesn't exist yet, SQLModel will create it with all columns
                # No migration needed
                return
            
            # Get all existing column names
            existing_columns = session.exec(text("""
                SELECT name FROM pragma_table_info('dca_strategy')
            """)).all()
            # Handle both tuple and string results from SQLModel
            existing_column_names = set()
            for col in existing_columns:
                if isinstance(col, tuple) and len(col) > 0:
                    existing_column_names.add(col[0])
                elif hasattr(col, '__getitem__'):
                    existing_column_names.add(col[0])
                else:
                    existing_column_names.add(str(col))
            
            # List of new percentile multiplier columns to add
            new_columns = [
                ('ahr999_multiplier_p10', 'REAL', None),  # Bottom 10% (EXTREME CHEAP)
                ('ahr999_multiplier_p25', 'REAL', None),  # 10-25% (Very Cheap)
                ('ahr999_multiplier_p50', 'REAL', None),  # 25-50% (Cheap)
                ('ahr999_multiplier_p75', 'REAL', None),  # 50-75% (Fair)
                ('ahr999_multiplier_p90', 'REAL', None),  # 75-90% (Expensive)
                ('ahr999_multiplier_p100', 'REAL', None),  # Top 10% (VERY EXPENSIVE)
                # AHR999 Fixed Range Strategy multipliers (8 ranges)
                ('ahr999_multiplier_r045', 'REAL', None),  # 0 - 0.45 (EXTREMELY CHEAP)
                ('ahr999_multiplier_r050', 'REAL', None),  # 0.45 - 0.5 (Very Cheap)
                ('ahr999_multiplier_r060', 'REAL', None),  # 0.5 - 0.6 (Cheap)
                ('ahr999_multiplier_r070', 'REAL', None),  # 0.6 - 0.7 (Fair)
                ('ahr999_multiplier_r080', 'REAL', None),  # 0.7 - 0.8 (Getting Expensive)
                ('ahr999_multiplier_r090', 'REAL', None),  # 0.8 - 0.9 (Expensive)
                ('ahr999_multiplier_r100', 'REAL', None),  # 0.9 - 1.0 (Very Expensive)
                ('ahr999_multiplier_r999', 'REAL', None),  # > 1.0 (EXTREMELY EXPENSIVE)
                ('unlimited_monthly_budget', 'BOOLEAN', 0),  # Default False
                ('accumulated_savings', 'REAL', 0.0),  # Default 0.0
                ('last_monthly_inflow', 'TIMESTAMP', None),  # Default None
                ('time_display_mode', 'TEXT', "'UTC'"),  # UTC or LOCAL
                ('fixed_dca_stop_price_usd', 'REAL', None),
            ]
            
            # Check and add each column
            for column_name, column_type, default_value in new_columns:
                if column_name not in existing_column_names:
                    logger.info(f"Adding '{column_name}' column to dca_strategy table...")
                    alter_sql = f"""
                        ALTER TABLE dca_strategy 
                        ADD COLUMN {column_name} {column_type}
                    """
                    if default_value is not None:
                        alter_sql = alter_sql.rstrip() + f" DEFAULT {default_value}"
                    session.exec(text(alter_sql))
                    logger.info(f"  ✓ Added {column_name}")
            
            session.commit()
            logger.info("Strategy table migration completed successfully")
    except Exception as e:
        # Log error and re-raise to ensure we know about the issue
        logger.error(f"Strategy table migration failed: {e}")
        import traceback
        traceback.print_exc()
        raise

def _migrate_users_table():
    """Add users.session_version to databases created before session revocation."""
    with Session(engine) as session:
        table_exists = session.exec(text(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='users'"
        )).first()
        if not table_exists:
            return
        existing_column_names = {
            row[0] for row in session.exec(text("SELECT name FROM pragma_table_info('users')")).all()
        }
        if 'funding_currency' not in existing_column_names:
            session.exec(text(
                "ALTER TABLE users ADD COLUMN funding_currency TEXT NOT NULL DEFAULT 'EUR'"
            ))
            session.commit()
        if 'session_version' not in existing_column_names:
            logger.info("Adding 'session_version' column to users table...")
            session.exec(text(
                "ALTER TABLE users ADD COLUMN session_version INTEGER NOT NULL DEFAULT 0"
            ))
            session.commit()


def _migrate_global_settings_table():
    """Add the cold wallet columns; existing balances keep an unknown (NULL) source and no keys."""
    with Session(engine) as session:
        table_exists = session.exec(text(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='global_settings'"
        )).first()
        if not table_exists:
            return
        existing_column_names = {
            row[0] for row in session.exec(text("SELECT name FROM pragma_table_info('global_settings')")).all()
        }
        if 'cold_wallet_source' not in existing_column_names:
            logger.info("Adding 'cold_wallet_source' column to global_settings table...")
            session.exec(text("ALTER TABLE global_settings ADD COLUMN cold_wallet_source VARCHAR"))
            session.commit()
        if 'cold_wallet_keys_encrypted' not in existing_column_names:
            logger.info("Adding 'cold_wallet_keys_encrypted' column to global_settings table...")
            session.exec(text("ALTER TABLE global_settings ADD COLUMN cold_wallet_keys_encrypted VARCHAR"))
            session.commit()


def _migrate_etp_holdings_table():
    """Add the fee schedule; a holding saved before it follows the issuer's (NULL)."""
    with Session(engine) as session:
        table_exists = session.exec(text(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='etp_holdings'"
        )).first()
        if not table_exists:
            return
        existing_column_names = {
            row[0] for row in session.exec(text("SELECT name FROM pragma_table_info('etp_holdings')")).all()
        }
        if 'fee_changes' not in existing_column_names:
            logger.info("Adding 'fee_changes' column to etp_holdings table...")
            session.exec(text("ALTER TABLE etp_holdings ADD COLUMN fee_changes VARCHAR"))
            session.commit()


def _drop_summary_api_settings_table():
    """Drop the removed LLM summary settings, which held an encrypted API key."""
    with Session(engine) as session:
        session.exec(text("DROP TABLE IF EXISTS summary_api_settings"))
        session.commit()


def create_db_and_tables():
    # Create all tables first (this will create new tables with all columns)
    SQLModel.metadata.create_all(engine)
    # Then run migration to add columns to existing tables that might be missing them
    _migrate_transaction_table()
    _migrate_strategy_table()
    _migrate_users_table()
    _migrate_global_settings_table()
    _migrate_etp_holdings_table()
    _drop_summary_api_settings_table()
    # Initialize global settings singleton
    _init_global_settings()


def _init_global_settings():
    """
    Ensure GlobalSettings singleton exists with sane defaults.
    This pattern guarantees exactly one settings record (id=1).
    """
    from dca_service.models import GlobalSettings
    
    with Session(engine) as session:
        settings = session.get(GlobalSettings, 1)
        if not settings:
            logger.info("Initializing GlobalSettings with defaults")
            settings = GlobalSettings(id=1, cold_wallet_balance=0.0)
            session.add(settings)
            session.commit()
            logger.info("GlobalSettings initialized successfully")

def get_session():
    with Session(engine) as session:
        yield session
