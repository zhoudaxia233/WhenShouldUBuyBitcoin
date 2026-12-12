import numpy as np
import pandas as pd
import pytest

from whenshouldubuybitcoin import visualization as charts
from whenshouldubuybitcoin import daily_report


def sample(n=400):
    dates = pd.date_range("2020-01-01", periods=n)
    i = np.arange(n)
    return (
        pd.DataFrame(dict(date=dates, close_price=100 + i)),
        pd.DataFrame(
            dict(
                date=dates,
                real_yield=i / 100,
                baa=3 - i / 1000,
                net_liquidity_bil=6000 - i,
                sofr=6,
                funding_bp=-1,
                hy_oas=4,
                move=99,
                nfci=-0.2,
            )
        ),
    )


def test_live_plot_includes_last_day_without_label(monkeypatch, tmp_path):
    btc, macro = sample()
    figures = []
    monkeypatch.setattr(
        charts, "write_chart_html", lambda fig, *a, **k: figures.append(fig)
    )
    monkeypatch.setattr(charts, "add_info_modal_script", lambda *a, **k: None)
    charts.plot_macro_risk_score(btc, macro, str(tmp_path / "test.html"), False)
    assert pd.Timestamp(figures[0].data[0].x[-1]) == btc.date.iloc[-1]


def test_calendar_label_and_stale_gap():
    btc, macro = sample()
    f = charts.compute_macro_risk_frame(btc.drop(330), macro.iloc[:-20]).set_index(
        "date"
    )
    assert pd.isna(f.loc[btc.date[299], "fwd_30d_return_pct"])
    assert pd.isna(f.iloc[-1].net_liquidity_bil)


def test_publication_pairing_and_expiry():
    from whenshouldubuybitcoin.macro import available_daily

    dates = pd.date_range("2025-01-01", periods=2)
    raw = pd.DataFrame(
        dict(
            date=dates,
            walcl=[900000, np.nan],
            tga=[80000, np.nan],
            rrp=[500, 490],
            sofr=[6, 6],
            iorb=[np.nan, 6.01],
            sloos=[7, np.nan],
            nfci=[1, np.nan],
        )
    )
    d = available_daily(raw, "2025-06-30").set_index("date")
    assert pd.isna(d.net_liquidity_bil.iloc[0])
    assert d.net_liquidity_bil.iloc[3] == 330
    assert pd.isna(d.funding_bp.iloc[2])
    assert d.funding_bp.iloc[6] == pytest.approx(-1)
    assert pd.isna(d.nfci.iloc[4])
    assert pd.isna(d.sloos.iloc[60])
    assert d.sloos.iloc[110] == 7
    assert pd.isna(d.funding_bp.iloc[12])
    assert pd.isna(d.net_liquidity_bil.iloc[20])


def test_regime_independent_of_price_and_future():
    btc, macro = sample()
    early = charts.compute_macro_risk_frame(btc[:300], macro[:300])
    btc.close_price *= 2
    full = charts.compute_macro_risk_frame(btc, macro)
    pd.testing.assert_series_equal(early.environment, full.environment[:300])
    assert full.environment.iloc[-1] == "Tightening / flat or narrower spreads"
    assert full.liquidity_change.iloc[-1] == -90


def test_path_and_next_close():
    from whenshouldubuybitcoin.macro import outcomes

    p = pd.Series([999.0, 100.0, 200.0, 80.0, 110.0])
    y = outcomes(p, 3)
    assert y.iloc[0]["return"] == pytest.approx(10)
    assert y.iloc[0].drawdown == pytest.approx(-60)
    assert y.iloc[0].beat_dca
    assert y.iloc[1:].isna().all().all()
    assert outcomes(p.mask(p == 200), 3).isna().all().all()


def test_high_sofr_alone_is_not_stress():
    btc, macro = sample()
    btc = btc.assign(
        ma_50=1, ma_200=1, ma_spread=0, golden_cross=False, death_cross=False
    )
    report = daily_report.build_report_payload(btc, macro_df=macro)
    section = next(
        x for x in report["sections"] if x["chart"] == "Funding & Credit Stress"
    )
    assert daily_report._market_conclusion(section)[0] == "SOFR − IORB is -1.0 bp."


def test_daily_canary_no_sizing_score_or_stale_signal():
    btc, macro = sample()
    btc = btc.assign(
        ma_50=1, ma_200=1, ma_spread=0, golden_cross=False, death_cross=False
    )
    for data, expected in [
        (macro, "Tightening / flat or narrower spreads"),
        (macro[:-20], "Unavailable"),
    ]:
        result = daily_report.build_report_payload(btc, macro_df=data)
        sections = {s["chart"]: s["metrics"] for s in result["sections"]}
        assert sections["Macro Canary"]["environment"] == expected
        assert "Macro Risk Score" not in sections
        assert "stress_flags" not in sections["Funding & Credit Stress"]
        assert sections["Macro Canary"]["validation_through"] == str(
            btc.date.iloc[-32].date()
        )


def test_good_friday_sofr_not_known_on_saturday():
    from whenshouldubuybitcoin.macro import available_daily

    raw = pd.DataFrame(dict(date=["2025-04-17"], sofr=[4.3], iorb=[4.4]))
    daily = available_daily(raw, "2025-04-23").set_index("date")
    assert daily.loc[:"2025-04-20", "funding_bp"].isna().all()
    assert daily.iloc[-1].funding_bp == -10


@pytest.mark.parametrize(
    "rate,credit,expected",
    [
        (1, 1, "Dual tightening"),
        (-1, 1, "Easing / wider spreads"),
        (-1, -1, "Easing / flat or narrower spreads"),
    ],
)
def test_credit_direction_and_expansion(rate, credit, expected):
    btc, macro = sample()
    macro.real_yield *= rate
    macro.baa *= -credit
    macro.net_liquidity_bil = 5000 + macro.index
    last = charts.compute_macro_risk_frame(btc, macro).iloc[-1]
    assert last.environment == expected
    assert bool(last.expanding_improving) == (credit < 0)
    assert bool(last.elevated) == (credit > 0)


def test_wrong_feed_is_not_silently_substituted(monkeypatch):
    from whenshouldubuybitcoin import data_fetcher
    from unittest.mock import Mock

    response = Mock(text="observation_date,IORB\n2024-01-02,4.0\n")
    monkeypatch.setattr(data_fetcher.requests, "get", lambda *a, **k: response)
    with pytest.raises(ValueError):
        data_fetcher.fetch_fred_series_csv_public("SOFR", start_date="2024-01-01")


def test_block_interval_of_constant_paired_gain():
    from whenshouldubuybitcoin.macro import block_interval

    assert list(block_interval(np.ones(32))) == [1, 1]


@pytest.mark.parametrize(
    "rates, liquidity, credit, label, zh",
    [
        (0.26, -101, -0.01, "Mild headwind for BTC", "对 BTC 轻度利空"),
        (0.26, -101, 0.2, "Strong headwind for BTC", "对 BTC 强利空"),
        (-0.26, 101, -0.2, "Strong tailwind for BTC", "对 BTC 强利好"),
        (-0.26, 101, 0.2, "Mild tailwind for BTC", "对 BTC 轻度利好"),
        (0, 0, 0, "No clear impact on BTC", "对 BTC 暂无明显影响"),
        (1, 100, 0, "Mixed signals for BTC", "对 BTC 利好利空并存"),
        (1, np.nan, 1, "BTC impact unknown", "数据不足"),
    ],
)
def test_plain_language_outlook(rates, liquidity, credit, label, zh):
    from whenshouldubuybitcoin.macro import outlook

    m = dict(rates_change=rates, liquidity_change=liquidity, credit_change=credit)
    assert outlook(m)[0] == label
    en, chinese = daily_report._market_conclusion(
        {"chart": "Macro Canary", "metrics": m}
    )
    assert en.startswith(label)
    assert chinese.startswith(zh)


def test_outlook_matches_chart_and_daily_report(tmp_path):
    btc, macro = sample()
    btc = btc.assign(
        ma_50=1, ma_200=1, ma_spread=0, golden_cross=False, death_cross=False
    )
    report = daily_report.build_report_payload(btc, macro_df=macro)
    m = next(s["metrics"] for s in report["sections"] if s["chart"] == "Macro Canary")
    path = tmp_path / "macro.html"
    charts.plot_macro_risk_score(btc, macro, str(path), False)
    assert m["outlook"] == "Mild headwind for BTC"
    assert m["outlook"] in path.read_text()
    assert m["explanation"] in path.read_text()
    assert m["guidance"] == "Keep investing regularly. Use valuation for extra buys."
    assert m["guidance"] in path.read_text()


@pytest.mark.parametrize(
    "rates,cash,credit,en,zh",
    [
        (1, -1, 1, "Keep cash in reserve. Avoid leverage.", "保留现金余量，避免杠杆。"),
        (
            1,
            -1,
            -1,
            "Keep investing regularly. Use valuation for extra buys.",
            "维持定投，加仓看估值。",
        ),
        (
            -1,
            1,
            -1,
            "Keep investing regularly. Avoid chasing rallies.",
            "维持定投，避免追高。",
        ),
        (-1, 1, 1, "Stick to your accumulation plan.", "按计划积累。"),
        (0, 0, 0, "Use BTC valuation as your guide.", "以估值为准。"),
        (1, 1, 0, "Use BTC valuation as your guide.", "以估值为准。"),
        (None, 1, 0, None, None),
    ],
)
def test_bilingual_guidance(rates, cash, credit, en, zh):
    from whenshouldubuybitcoin.macro import outlook

    m = dict(rates_change=rates, liquidity_change=cash, credit_change=credit)
    section = {"chart": "Macro Canary", "metrics": m}
    for language, expected, summary in (
        (False, en, daily_report._deterministic_en_summary),
        (True, zh, daily_report._deterministic_zh_summary),
    ):
        label, reason, guidance = outlook(m, zh=language)
        assert guidance == expected
        text = summary(section)
        assert text.startswith(label)
        assert text.endswith(expected or reason)
