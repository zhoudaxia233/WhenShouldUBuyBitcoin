"""Offline evaluation from a frozen directory of observation-date CSVs."""

import argparse
import hashlib
from pathlib import Path
import numpy as np
import pandas as pd

from whenshouldubuybitcoin.macro import (
    SOURCES,
    block_interval,
    available_daily,
    features,
    classify,
    outcomes,
    calendar,
)
from whenshouldubuybitcoin.signal_backtest import known_rank

SPLIT = pd.Timestamp("2024-01-01")
END = pd.Timestamp("2026-09-30")
CANDIDATES = "real_yield rates_change sofr funding_bp hy_oas hy_change baa credit_change liquidity_change move dollar_growth loans_growth sloos nfci legacy equal".split()


def read_inputs(root, btc):
    series = {}
    for key, (code, *_) in {**SOURCES, "avg": ("WTREGEN",)}.items():
        file = root / (code.lstrip("^") + ".csv")
        print(code, hashlib.sha256(file.read_bytes()).hexdigest())
        data = pd.read_csv(file, index_col=0, parse_dates=[0])
        series[key] = data[code.lstrip("^")]
    print("BTC", hashlib.sha256(btc.read_bytes()).hexdigest())
    raw = (
        pd.DataFrame(series)
        .sort_index()
        .loc["2014-01-01":END]
        .rename_axis("date")
        .reset_index()
    )
    return raw, calendar(
        pd.read_csv(btc, usecols=["date", "close_price"])
    ).close_price.loc[:END]


def panel(raw, price, delay):
    d = features(available_daily(raw, END, delay).set_index("date"))
    # Reconstruct the original same-date intersection and daily carry for comparison only.
    old = calendar(raw)
    net = ((old.walcl - old.avg) / 1000 - old.rrp).shift(3 + delay).ffill()
    ranks = pd.concat(
        [1 - known_rank(net.diff(90), 180)]
        + [known_rank(d[c], 180) for c in ("sofr", "move", "hy_oas")],
        axis=1,
    )
    d["legacy"] = ranks @ np.array([0.35, 0.20, 0.20, 0.25])
    d["equal"] = ranks.mean(axis=1, skipna=False)
    d["trend"] = price / price.rolling(200).mean()
    d["net_difference"] = d.net_liquidity_bil - net
    return classify(d)


def sample(d, price, horizon):
    grid = pd.date_range("2015-01-01", END, freq=f"{horizon}D")
    s = d.join(outcomes(price, horizon)).reindex(grid).dropna(subset=["return"])
    s["train"] = s.index + pd.Timedelta(days=horizon + 1) < SPLIT
    return s[s.train | (s.index >= SPLIT)]


def describe(s):
    cols = CANDIDATES + ["return", "drawdown"]
    print("counts", s[cols].count().to_dict())
    print(s[cols].corr(method="spearman", min_periods=6).round(2).to_string())
    print("median abs net difference bn", s.net_difference.abs().median())
    print("SOFR >=5 spread bp", s.loc[s.sofr >= 5, "funding_bp"].describe())
    print("funding bp", s.funding_bp.describe())


def forecast(s):
    print(
        "base candidate n_train n_test, then for return and drawdown: base MAE, gain, half gains, low, high"
    )
    for base in ["nfci", "trend"]:
        for name in CANDIDATES:
            if name == base:
                continue
            a = s.dropna(subset=[base, name])
            train = a.train.to_numpy()
            n = train.sum()
            if n < 24 or len(a) - n < 12:
                print(base, name, "insufficient", n, len(a) - n)
                continue
            x = np.column_stack([np.ones(len(a)), a[base], a[name]])
            results = []
            for target in ["return", "drawdown"]:
                y = a[target].to_numpy()

                def error(design):
                    coef = np.linalg.lstsq(design[train], y[train], rcond=None)[0]
                    return np.abs(y[~train] - design[~train] @ coef)

                baseline = error(x[:, :2])
                gain = baseline - error(x)
                results.extend(
                    [
                        baseline.mean(),
                        gain.mean(),
                        *[part.mean() for part in np.array_split(gain, 2)],
                        *block_interval(gain),
                    ]
                )
            print(base, name, n, len(a) - n, " ".join(f"{r:.3f}" for r in results))


def regimes(s):
    def stats(x):
        return [
            len(x),
            *x[["return", "drawdown"]].median(),
            x.drawdown.min(),
            x.beat_dca.mean(),
        ]

    for train, group in s.groupby("train"):
        print("development", train)
        for label, rows in group.groupby("environment"):
            print(label, np.round(stats(rows), 3))
        print("all", np.round(stats(group), 3))
        print(
            "easing elevated",
            np.round(
                stats(group[(group.rates_change < 0) & group.elevated.eq(True)]), 3
            ),
        )
        print(
            "expanding improving",
            np.round(stats(group[group.expanding_improving.eq(True)]), 3),
        )


def accumulation(d, price):
    for start, stop in [
        ("2015-01-01", "2023-12-31"),
        (SPLIT, END),
        ("2015-01-01", END),
    ]:
        p = price.loc[start:stop]
        if (
            p.empty
            or p.index[0] != pd.Timestamp(start)
            or p.index[-1] != pd.Timestamp(stop)
            or not (np.isfinite(p) & p.gt(0)).all()
        ):
            raise ValueError("DCA requires a complete, positive close series")
        wait = d.environment.shift().reindex(p.index).eq("Dual tightening")
        future = p.shift(-30).fillna(p.iloc[-1])
        base = (1 / p).sum()
        delayed = (1 / p.where(~wait, future)).sum()
        print(
            "DCA", start, len(p), wait.sum(), base, delayed, 100 * (delayed / base - 1)
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--btc", type=Path, default=Path("docs/data/btc_metrics.csv"))
    parser.add_argument("--evaluate", action="store_true")
    args = parser.parse_args()
    raw, price = read_inputs(args.directory, args.btc)
    for delay in [0, 7] if args.evaluate else [0]:
        d = panel(raw, price, delay)
        s = sample(d, price, 30)
        if not args.evaluate:
            describe(s[s.train])
            return
        print("delay", delay)
        describe(s[~s.train])
        forecast(s)
        for horizon in (30, 90):
            print("horizon", horizon)
            regimes(sample(d, price, horizon))
        accumulation(d, price)


if __name__ == "__main__":
    main()
