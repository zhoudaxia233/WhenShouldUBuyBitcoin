"""Calendar-day macro diagnostics. Inputs are latest vintages, not ALFRED."""

import numpy as np
import pandas as pd

# Observation date -> (FRED id, availability buffer, maximum carry after buffer).
# SOFR and IORB must be matched BEFORE shifting across policy changes.
SOURCES = {
    "walcl": ("WALCL", 3, 10),
    "tga": ("WDTGAL", 3, 10),
    "rrp": ("RRPONTSYD", 1, 5),
    "real_yield": ("DFII10", 2, 5),
    "baa": ("BAA10Y", 3, 5),
    "hy_oas": ("BAMLH0A0HYM2", 3, 5),
    "sofr": ("SOFR", 5, 5),
    "iorb": ("IORB", 5, 5),
    "nfci": ("NFCI", 7, 10),
    "dollar": ("DTWEXBGS", 10, 5),
    "loans": ("TOTLL", 12, 10),
    "sloos": ("DRTSCILM", 100, 110),
    "move": ("^MOVE", 1, 5),
}


def calendar(frame):
    df = frame.copy()
    df["date"] = pd.to_datetime(df.date).dt.tz_localize(None).dt.normalize()
    return df.set_index("date").sort_index().asfreq("D")


def available_daily(raw, end, extra_delay=0):
    """Align before subtracting stocks. Never fill missing quotes across rate legs."""
    obs = (
        calendar(raw).reindex(columns=list(SOURCES)).replace([np.inf, -np.inf], np.nan)
    )
    obs["funding_bp"] = ((obs.sofr - obs.iorb) * 100).round(6)
    d = pd.DataFrame(index=pd.date_range(obs.index.min(), end, name="date"))
    for name in obs:
        _, lag, age = SOURCES["sofr" if name == "funding_bp" else name]
        quoted = obs[name].dropna()
        d[name] = (
            quoted.shift(lag + extra_delay, freq="D").reindex(d.index).ffill(limit=age)
        )
    d["walcl_bil"] = d.walcl / 1000
    d["tga_bil"] = d.tga / 1000
    d["rrp_bil"] = d.rrp
    d["net_liquidity_bil"] = d.walcl_bil - d.tga_bil - d.rrp_bil
    return d.reset_index()


def outcomes(price, horizon):
    """Signal after close t. Buy at t+1. Include both endpoints in drawdown."""
    path = pd.concat([price.shift(-i) for i in range(1, horizon + 2)], axis=1)
    valid = (path.gt(0) & np.isfinite(path)).all(axis=1)
    path = path.where(valid, axis=0)
    entry = path.iloc[:, 0]
    return pd.DataFrame(
        {
            "return": (path.iloc[:, -1] / entry - 1) * 100,
            "drawdown": (path / path.cummax(axis=1) - 1).min(axis=1) * 100,
            "beat_dca": (1 / entry > (1 / path.iloc[:, :-1]).mean(axis=1))
            .astype(float)
            .where(valid),
        }
    )


def features(d):
    f = d.copy()
    f["rates_change"] = f.real_yield.diff(90)
    f["credit_change"] = f.baa.diff(30)
    f["hy_change"] = f.hy_oas.diff(30)
    f["liquidity_change"] = f.net_liquidity_bil.diff(90)
    for col in ["dollar", "loans"]:
        f[col + "_growth"] = f[col].pct_change(90, fill_method=None) * 100
    return f


def classify(f):
    """Keep direction separate from elevated levels and from BTC valuation."""
    rates, credit = f.rates_change, f.credit_change
    elevated = f.baa.shift().rolling(365, min_periods=180).quantile(0.75)
    f["elevated"] = f.baa.gt(elevated).where(elevated.notna() & f.baa.notna())
    f["expanding_improving"] = ((f.liquidity_change > 0) & (credit < 0)).where(
        f.liquidity_change.notna() & credit.notna()
    )
    f["environment"] = np.select(
        [
            rates.isna() | credit.isna(),
            (rates > 0) & (credit > 0),
            rates > 0,
            (rates < 0) & (credit > 0),
            rates < 0,
            credit > 0,
        ],
        [
            "Unavailable",
            "Dual tightening",
            "Tightening / flat or narrower spreads",
            "Easing / wider spreads",
            "Easing / flat or narrower spreads",
            "Flat rates / wider spreads",
        ],
        default="Flat rates / flat or narrower spreads",
    )
    return f


def compute_macro_risk_frame(btc_df, macro_df):
    """Daily availability table in, live readings plus separately masked labels out."""
    price = calendar(btc_df).close_price
    d = calendar(macro_df)
    for c in (
        "real_yield",
        "baa",
        "hy_oas",
        "net_liquidity_bil",
        "dollar",
        "loans",
        "sloos",
        "nfci",
        "funding_bp",
        "move",
    ):
        if c not in d:
            d[c] = np.nan
    f = classify(features(d)).reindex(price.index)
    f["environment"] = f.environment.fillna("Unavailable")
    f["close_price"] = price
    f["fwd_30d_return_pct"] = outcomes(price, 30)["return"]
    return f.reset_index()


def block_interval(gain):
    """Exploratory paired mean gain interval, circular blocks of three windows."""
    n = len(gain)
    starts = np.random.default_rng(20261212).integers(n, size=(5000, (n + 2) // 3))
    indices = (starts[:, :, None] + np.arange(3)).reshape(len(starts), -1)[:, :n] % n
    return np.quantile(gain[indices].mean(axis=1), [0.025, 0.975])


def outlook(readings, *, zh=False):
    """Describe agreement across three trends, independent of BTC or trade sizing."""
    rates, cash, credit = (
        readings.get(key)
        for key in ("rates_change", "liquidity_change", "credit_change")
    )
    if any(pd.isna(x) or not np.isfinite(x) for x in (rates, cash, credit)):
        return (
            ("数据不足", "暂时无法判断宏观影响。", None)
            if zh
            else ("BTC impact unknown", "Some macro readings are unavailable.", None)
        )

    directions = (np.sign(rates), -np.sign(cash), np.sign(credit))
    pressure, relief = directions.count(1), directions.count(-1)
    guidance = "以估值为准。" if zh else "Use BTC valuation as your guide."
    if pressure == 3:
        label = "对 BTC 强利空" if zh else "Strong headwind for BTC"
        guidance = (
            "保留现金余量，避免杠杆。"
            if zh
            else "Keep cash in reserve. Avoid leverage."
        )
    elif relief == 3:
        label = "对 BTC 强利好" if zh else "Strong tailwind for BTC"
        guidance = (
            "维持定投，避免追高。"
            if zh
            else "Keep investing regularly. Avoid chasing rallies."
        )
    elif pressure >= 2:
        label = "对 BTC 轻度利空" if zh else "Mild headwind for BTC"
        guidance = (
            "维持定投，加仓看估值。"
            if zh
            else "Keep investing regularly. Use valuation for extra buys."
        )
    elif relief >= 2:
        label = "对 BTC 轻度利好" if zh else "Mild tailwind for BTC"
        guidance = "按计划积累。" if zh else "Stick to your accumulation plan."
    elif pressure and relief:
        label = "对 BTC 利好利空并存" if zh else "Mixed signals for BTC"
    else:
        label = "对 BTC 暂无明显影响" if zh else "No clear impact on BTC"

    if zh:
        changes = ["下降", "持平", "上升"]
        reason = (
            f"实际利率{changes[int(np.sign(rates)) + 1]}，"
            f"净流动性{changes[int(np.sign(cash)) + 1]}，"
            f"信用利差{['收窄', '持平', '扩大'][int(np.sign(credit)) + 1]}。"
        )
    else:
        changes = ["fell", "held steady", "rose"]
        reason = (
            f"Real rates {changes[int(np.sign(rates)) + 1]}, "
            f"liquidity {changes[int(np.sign(cash)) + 1]} and "
            f"credit spreads {['narrowed', 'held steady', 'widened'][int(np.sign(credit)) + 1]}."
        )
    return label, reason, guidance
