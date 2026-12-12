import pandas as pd

from whenshouldubuybitcoin import daily_report


def test_outcome_cutoff_unknown_without_a_full_path():
    dates = pd.date_range("2026-09-01", periods=30)
    btc = pd.DataFrame(
        dict(
            date=dates,
            close_price=100,
            ma_50=100,
            ma_200=100,
            ma_spread=0,
            golden_cross=False,
            death_cross=False,
        )
    )
    macro = pd.DataFrame(dict(date=dates, real_yield=2, baa=1))
    result = daily_report.build_report_payload(btc, macro_df=macro)
    canary = next(
        s["metrics"] for s in result["sections"] if s["chart"] == "Macro Canary"
    )
    assert canary["validation_through"] is None
    assert canary["environment"] == "Unavailable"


def test_canary_history_uses_only_data_known_each_day():
    import numpy as np

    days = 600
    dates = pd.date_range("2024-01-01", periods=days, freq="D")
    i = np.arange(days)
    btc_df = pd.DataFrame({"date": dates, "close_price": 50_000.0 + 100.0 * i})
    macro_df = pd.DataFrame(
        {
            "date": dates,
            "net_liquidity_bil": 6_000.0 + 200.0 * np.sin(i / 40.0),
            "baa": 2 + np.sin(i / 10),
            "real_yield": 4.0 + np.sin(i / 50.0),
            "move": 100.0 + 20.0 * np.sin(i / 30.0),
            "hy_oas": 4.0 + np.sin(i / 60.0),
        }
    )
    early = daily_report.compute_macro_risk_frame(
        btc_df.iloc[:400], macro_df.iloc[:400]
    )
    full = daily_report.compute_macro_risk_frame(btc_df, macro_df)
    compare = early[["date", "elevated"]].merge(
        full[["date", "elevated"]], on="date", suffixes=("_early", "_full")
    )
    assert len(compare) == len(early) > 0
    pd.testing.assert_series_equal(
        compare.elevated_early, compare.elevated_full, check_names=False
    )


def test_canary_ranks_use_macro_history_before_btc_prices_start():
    import numpy as np

    macro_dates = pd.date_range("2020-01-01", periods=900, freq="D")
    i = np.arange(900)
    macro_df = pd.DataFrame(
        {
            "date": macro_dates,
            "net_liquidity_bil": 6_000.0 + 200.0 * np.sin(i / 40.0),
            "baa": 2 + np.sin(i / 10),
            "real_yield": 4.0 + np.sin(i / 50.0),
            "move": 100.0 + 20.0 * np.sin(i / 30.0),
            "hy_oas": 4.0 + np.sin(i / 60.0),
        }
    )
    # BTC prices only cover the last 100 macro days
    btc_df = pd.DataFrame({"date": macro_dates[-100:], "close_price": 60_000.0})
    scored = daily_report.compute_macro_risk_frame(btc_df, macro_df)
    assert len(scored) == 100
    assert scored.elevated.notna().all()
    assert scored.environment.ne("Unavailable").all()
