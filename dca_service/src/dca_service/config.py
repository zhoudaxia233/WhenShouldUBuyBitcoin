from pydantic_settings import BaseSettings, SettingsConfigDict
import secrets
import subprocess
import sys
import tomllib
from pathlib import Path

# Both values are published in this open-source repository. Anyone could sign a
# login cookie with them, so they are refused instead of used.
DEV_SESSION_SECRET_DEFAULT = "dev-secret-change-in-production-12345678901234567890"
ENV_EXAMPLE_SESSION_SECRET = "CHANGE_ME_TO_RANDOM_32_BYTE_STRING"
PUBLIC_SESSION_SECRETS = {DEV_SESSION_SECRET_DEFAULT, ENV_EXAMPLE_SESSION_SECRET}


def _find_repo_root() -> Path:
    """Find repository root by locating pyproject.toml."""
    for parent in Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").exists():
            return parent
    return Path.cwd()


def _detect_app_version() -> str:
    """Read version from pyproject.toml; fallback to dev tag."""
    repo_root = _find_repo_root()
    pyproject_path = repo_root / "pyproject.toml"

    try:
        with pyproject_path.open("rb") as fh:
            pyproject = tomllib.load(fh)
        return pyproject.get("project", {}).get("version", "0.0.0-dev")
    except Exception:
        return "0.0.0-dev"


def _detect_commit_sha() -> str:
    """Resolve current git short SHA; fallback to empty string."""
    repo_root = _find_repo_root()
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=repo_root,
            check=True,
            capture_output=True,
            text=True,
        )
        return result.stdout.strip()
    except Exception:
        return ""


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./dca.db"
    METRICS_CSV_PATH: str = "../docs/data/btc_metrics.csv"
    METRICS_MAX_AGE_HOURS: int = 48
    METRICS_BACKEND: str = "realtime"  # "csv" or "realtime"
    METRICS_FALLBACK_TO_CSV: bool = True
    # A wealth distribution JSON copied onto the server when BitInfoCharts blocks
    # it; used before the bundled copy, so updating it needs no redeploy.
    WEALTH_DISTRIBUTION_SNAPSHOT_PATH: str = ""
    API_V1_STR: str = "/api"
    PROJECT_NAME: str = "SatsFlow"
    APP_VERSION: str = _detect_app_version()
    APP_COMMIT_SHA: str = _detect_commit_sha()
    BINANCE_CRED_ENC_KEY: str = ""  # Required for saving credentials
    DCA_QUOTE_ASSET: str = "USDC"
    
    # Email Notification Settings
    EMAIL_ENABLED: bool = False
    EMAIL_SMTP_HOST: str = ""
    EMAIL_SMTP_PORT: int = 587  # Default TLS port
    EMAIL_SMTP_USER: str = ""
    EMAIL_SMTP_PASSWORD: str = ""
    EMAIL_FROM: str = ""
    EMAIL_TO: str = ""

    # Logging Settings
    LOG_LEVEL: str = "INFO"
    LOG_FILE_PATH: str = "logs/dca_service.log"

    # Static analysis generation
    STATIC_GENERATION_SCHEDULE_ENABLED: bool = True
    STATIC_GENERATION_SCHEDULE_HOUR_UTC: int = 0
    STATIC_GENERATION_SCHEDULE_MINUTE_UTC: int = 30
    
    # Session Settings (for authentication)
    # WARNING: In production, MUST set a strong random SESSION_SECRET
    # Generate with: python -c "import secrets; print(secrets.token_urlsafe(32))"
    # Unset: a random per-process secret is used, so logins end on every restart.
    SESSION_SECRET: str = ""
    SESSION_COOKIE_NAME: str = "dca_session"
    SESSION_COOKIE_HTTPS_ONLY: bool = False  # Must be True in production with HTTPS. False for local HTTP development.
    SESSION_COOKIE_SAMESITE: str = "lax"  # "lax" or "strict" for CSRF protection
    SESSION_MAX_AGE: int = 86400  # 24 hours in seconds
    DCA_REQUIRE_SECURE_SESSION: bool = False
    LOCAL_TIMEZONE: str = "Europe/Berlin"  # Used when strategy time_display_mode is LOCAL

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


def _resolve_session_secret(settings: "Settings") -> None:
    """Make sure SESSION_SECRET is something only this server knows.

    - A publicly known value always refuses to boot.
    - Unset with DCA_REQUIRE_SECURE_SESSION=true (production) refuses to boot.
    - Unset otherwise falls back to a random per-process secret, with a warning.
    """
    generate_hint = (
        "Generate one with "
        "`python -c \"import secrets; print(secrets.token_urlsafe(32))\"` and set it in .env."
    )
    if settings.SESSION_SECRET in PUBLIC_SESSION_SECRETS:
        raise RuntimeError(f"SESSION_SECRET is publicly known. {generate_hint}")
    if settings.SESSION_SECRET:
        return
    if settings.DCA_REQUIRE_SECURE_SESSION:
        raise RuntimeError(f"SESSION_SECRET is not set. {generate_hint}")
    settings.SESSION_SECRET = secrets.token_urlsafe(32)
    print(
        "WARNING: SESSION_SECRET is not set; using a random one, so logins end on restart. "
        + generate_hint,
        file=sys.stderr,
    )


settings = Settings()
_resolve_session_secret(settings)
