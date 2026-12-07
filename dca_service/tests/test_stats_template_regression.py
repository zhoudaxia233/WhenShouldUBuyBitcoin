from pathlib import Path
import re


def _load_stats_template() -> str:
    template_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "dca_service"
        / "templates"
        / "stats.html"
    )
    return template_path.read_text(encoding="utf-8")


def _load_shared_header_template() -> str:
    template_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "dca_service"
        / "templates"
        / "_shared_header.html"
    )
    return template_path.read_text(encoding="utf-8")


def test_stats_mobile_clears_floating_bottom_nav():
    """The stats page reserves bottom space so the chart and its range buttons
    clear the fixed mobile bottom nav."""
    html = _load_stats_template()
    mobile_css = html.split("@media (max-width: 767.98px)", 1)[1]

    assert "env(safe-area-inset-bottom)" in mobile_css
    nav_clear_block = mobile_css[
        mobile_css.index("body.stats-page {") : mobile_css.index("body.stats-page {") + 220
    ]
    assert "padding-bottom:" in nav_clear_block
    assert "env(safe-area-inset-bottom)" in nav_clear_block


def test_performance_chart_has_mobile_safe_wrapper_and_legend_config():
    html = _load_stats_template()
    assert 'class="pnl-chart-wrap"' in html
    assert ".pnl-chart-wrap {" in html
    # On desktop the chart fills the card beside the distribution table, never below 360px
    wrap = html[html.index(".pnl-chart-wrap {"):]
    wrap = wrap[:wrap.index("}")]
    assert "flex: 1 1 auto;" in wrap and "min-height: 360px;" in wrap
    assert "height: 340px;" in html
    assert "const isMobileViewport = window.matchMedia('(max-width: 575px)').matches;" in html
    assert "display: !isMobileViewport" in html


def test_performance_chart_uses_dedicated_performance_series():
    html = _load_stats_template()
    assert "function buildPerformanceChartSeries(data)" in html
    assert "const performanceLabels = Array.isArray(data.performance_dates)" in html
    assert "data: performanceInvested" in html
    assert "data: performanceValue" in html
    assert "latestWalletSummary.current_price" in html
    assert "renderChart(latestStatsPnlData);" in html


def test_performance_chart_does_not_reprice_invested_capital_from_wallet_avg_cost():
    html = _load_stats_template()
    chart_series_match = re.search(
        r"function buildPerformanceChartSeries\(data\) \{(?P<body>[\s\S]*?)\n        \}\n\n        function renderChart",
        html,
    )
    assert chart_series_match is not None
    chart_series_body = chart_series_match.group("body")

    assert "latestWalletSummary.total_btc * latestWalletSummary.hot_wallet_avg_price" not in chart_series_body
    assert "const walletInvested = performanceInvested[performanceInvested.length - 1] || 0;" in chart_series_body
    assert "performanceValue.push(walletValue);" in chart_series_body


def test_trading_style_supports_language_toggle_and_language_aware_request():
    html = _load_stats_template()
    assert 'id="tradingStyleLangEn"' in html
    assert 'id="tradingStyleLangZh"' in html
    assert "let tradingStyleLanguage = 'en';" in html
    assert "function applyTradingStyleLanguageUI()" in html
    assert "language=${encodeURIComponent(tradingStyleLanguage)}" in html


def test_trading_style_csv_export_ui_is_enabled():
    html = _load_stats_template()
    assert 'id="exportStyleCsvBtn"' in html
    assert 'id="tradingStylePromptPreview"' not in html
    assert "function downloadTradingStyleCsv()" in html
    assert "/api/stats/trading-style.csv?language=${encodeURIComponent(tradingStyleLanguage)}" in html
    assert "link.download = 'bitcoin-purchases.csv';" in html
    assert "trading-style-analysis.csv" not in html
    assert "await fetch(url)" in html
    assert "if (!response.ok)" in html
    assert "URL.createObjectURL(blob)" in html
    assert "window.location.href = url" not in html


def test_distribution_and_percentile_label_browser_cache_as_stale_data():
    html = _load_stats_template()
    assert "const STATS_CACHE_VERSION = 'v2';" in html
    assert "const PERCENTILE_CACHE_KEY = `stats_percentile_${STATS_CACHE_VERSION}`;" in html
    assert "const DISTRIBUTION_CACHE_KEY = `stats_distribution_${STATS_CACHE_VERSION}`;" in html
    assert "loadFromCache(PERCENTILE_CACHE_KEY) || loadFromCache('stats_percentile')" in html
    assert "loadFromCache(DISTRIBUTION_CACHE_KEY) || loadFromCache('stats_distribution')" in html
    assert "clearLegacyStatsCaches();" not in html
    assert "data_status: 'stale'" in html
    assert "Cached BitInfoCharts data" in html
    assert "stale BitInfoCharts data" in html
    assert "Distribution request failed" in html
    assert "return { ok: true, stale: true" in html
    assert "Promise.allSettled" in html


def test_distribution_and_percentile_label_static_fallback_data():
    html = _load_stats_template()
    assert "Bundled BitInfoCharts data" in html
    assert "Source: bundled BitInfoCharts data" in html
    assert "data.data_status === 'static'" in html
    assert "meta.data_status === 'static'" in html


def test_update_charts_moved_to_diagnostics():
    # It rebuilds every chart and the market data, not just Insights,
    # so it lives on the Diagnostics page (test_admin_data_sources.py).
    html = _load_stats_template()
    assert "regenerateStaticBtn" not in html
    assert "/api/static/regenerate" not in html
    assert "Update Charts" not in html
    assert "stats-actions-row" not in html
    assert "Force Refresh Data" not in html


def test_trading_style_uses_rule_data_only_without_ai_call():
    html = _load_stats_template()
    assert "/api/stats/trading-style?language=${encodeURIComponent(tradingStyleLanguage)}" in html
    assert "include_ai" not in html
    assert "const cacheKey = `stats_trading_style_${tradingStyleLanguage}`;" in html


def test_stats_page_uses_reference_dashboard_layout_without_visible_title_block():
    html = _load_stats_template()

    assert '<div class="page-title-block' not in html
    assert '<h1>Stats & Analytics</h1>' not in html
    assert 'class="stats-rank-hero dashboard-panel"' in html
    # No decorative watermark or made-up sparklines: every mark on Insights is data.
    assert 'class="stats-rank-watermark"' not in html
    assert "metric-sparkline" not in html
    assert 'class="stats-metrics-grid"' in html
    # Value, cost and P&L; fees and the fill count moved into question 4
    assert html.count('stats-metric-card dashboard-panel') == 3
    assert 'class="stats-analytics-grid"' in html
    assert 'class="trading-style-list"' in html


def test_stats_refresh_control_lives_in_header():
    html = _load_stats_template()
    header = _load_shared_header_template()

    assert 'id="refreshStatsBtn"' in header
    assert "Refresh analytics" in header
    assert "document.getElementById('refreshStatsBtn').addEventListener" not in html


def test_stats_mobile_lets_the_last_metric_card_span_the_row():
    html = _load_stats_template()
    mobile_css = html.split("@media (max-width: 575px)", 1)[1]

    assert "stats-transaction-card" not in html
    assert ".stats-metrics-grid > :last-child {" in mobile_css
    assert "grid-column: 1 / -1;" in mobile_css


def _between(html, start_marker, end_marker):
    start = html.index(start_marker)
    return html[start:html.index(end_marker, start)]


def test_insights_asks_four_questions_each_with_its_evidence_one_click_away():
    html = _load_stats_template()

    for card_id, question in [
        ("insightTiming", "Did your timing beat buying every day?"),
        ("insightValuation", "Did more of your money go in when bitcoin was cheaper?"),
        ("insightOwnBuys", "Did your own buys beat the scheduled ones?"),
        ("insightCosts", "What do fees cost you?"),
    ]:
        card = _between(html, f'id="{card_id}"', "</section>")
        assert question in card
        assert 'class="insight-headline"' in card
        assert '<details class="insight-evidence">' in card
        assert "<summary>Show how this is worked out</summary>" in card
        # The yes/no answer is spelled out, not left to the colour of the edge
        assert 'class="insight-verdict"' in card


def test_insights_valuation_shows_where_the_money_and_the_days_fell():
    html = _load_stats_template()
    card = _between(html, 'id="insightValuation"', "</section>")
    head = _between(card, 'class="insight-card-head"', 'class="insight-headline"')

    # The metric switch sits in the card's header row, not on a line of its own
    assert 'id="valuationMetricOptions"' in head
    assert 'id="valuationMix"' in card
    assert card.index('id="valuationMix"') < card.index('<details class="insight-evidence">')
    # The cheapest-month sentence is evidence, next to its chart
    evidence = _between(card, '<details class="insight-evidence">', "</details>")
    assert 'id="valuationMonthlyHeadline"' in evidence
    render = _between(html, "function renderValuationMix(", "function renderValuation(")
    assert "var(--dashboard-success)" in render and "var(--dashboard-danger)" in render
    assert re.search(r"#[0-9a-fA-F]{3,6}\b", render) is None


def test_insights_questions_come_before_rank_and_old_rules():
    html = _load_stats_template()

    assert html.index('id="insightTiming"') < html.index('class="stats-rank-hero dashboard-panel"')
    assert html.index('id="insightCosts"') < html.index('class="stats-analytics-grid"')
    older = _between(html, '<details class="stats-older-rules">', "</details>\n        <div class=\"stats-footer-version\">")
    assert '<div class="dashboard-panel stats-trading-panel">' in older


def test_insights_fee_totals_live_in_the_costs_question():
    html = _load_stats_template()
    costs = _between(html, 'id="insightCosts"', "</section>")

    for element_id in ("totalFeesUSD", "totalFeesBTC", "transactionCount", "transactionCountSubtext"):
        assert f'id="{element_id}"' in costs


def test_insights_loads_the_headline_helpers_and_the_api():
    html = _load_stats_template()

    assert "<script src=\"{{ asset_url('insights_view.js') }}\"></script>" in html
    assert "/api/stats/insights?window=${encodeURIComponent(insightWindow)}" in html
    assert "const cacheKey = `stats_insights_${insightWindow}`;" in html
    assert "loadInsights(true)" in html


def test_insights_charts_take_colours_from_theme_tokens_and_redraw_on_theme_change():
    html = _load_stats_template()
    charts = _between(html, "function renderInsightCharts()", "function updateInsightsUI(data)")

    assert "chartBase()" in charts
    assert re.search(r"#[0-9a-fA-F]{3,6}\b", charts) is None
    apply_theme = _between(html, "function applyTheme(theme)", "// Load Wealth Percentile")
    assert "renderInsightCharts();" in apply_theme


def test_insights_rank_card_says_it_counts_addresses():
    html = _load_stats_template()
    rank = _between(html, 'class="stats-rank-hero dashboard-panel"', 'class="stats-balance-badge"')

    assert "counts addresses, not people" in rank


def test_stats_mobile_layout_keeps_metrics_dense_before_charts():
    html = _load_stats_template()
    mobile_css = html.split("@media (max-width: 575px)", 1)[1]

    assert ".stats-metrics-grid {" in mobile_css
    assert "grid-template-columns: repeat(2, minmax(0, 1fr));" in mobile_css
    assert "grid-template-columns: 1fr;" not in mobile_css
    assert "gap: 10px;" in mobile_css
    assert ".stats-metric-card {" in mobile_css
    assert "min-height: 96px;" in mobile_css
    assert "padding: 12px;" in mobile_css


def test_distribution_table_has_rank_column_and_bar_renderer():
    html = _load_stats_template()

    assert "<th>Your Rank</th>" in html
    assert "colspan=\"3\"" in html
    assert "function percentileRankBarWidth(percentile)" in html
    assert 'class="rank-bar"' in html


def test_distribution_header_does_not_show_app_version_badge():
    html = _load_stats_template()
    header_start = html.index('<div class="dashboard-panel stats-distribution-card">')
    header_end = html.index('<div class="card-body p-0">', header_start)
    distribution_header = html[header_start:header_end]

    assert "Global Wealth Distribution" in distribution_header
    assert "version-badge" not in distribution_header
    assert 'class="stats-footer-version"' in html


def test_trading_style_uses_row_based_layout():
    html = _load_stats_template()

    assert 'class="trading-style-row"' in html
    assert 'class="trading-style-row-icon"' in html
    assert 'class="trading-style-row-label" id="tradingStyleLabelTags"' in html
    assert 'class="trading-style-row-content" id="tradingStyleStats"' in html


def test_trading_style_status_is_aligned_under_header_title():
    html = _load_stats_template()

    header_start = html.index('<div class="dashboard-panel stats-trading-panel">')
    body_start = html.index('<div class="card-body">', header_start)
    header_html = html[header_start:body_start]
    body_html = html[body_start:html.index('<div class="trading-style-list">', body_start)]

    assert 'class="trading-style-heading"' in header_html
    assert 'id="tradingStyleTitle"' in header_html
    assert 'id="tradingStyleStatus"' in header_html
    assert 'id="tradingStyleStatus"' not in body_html


def test_stats_uses_only_inline_version_badge_to_avoid_fixed_overlap():
    html = _load_stats_template()

    assert 'class="version-badge position-static m-0"' in html
    assert html.count('class="version-badge') == 1


def test_distribution_current_row_highlight_is_reapplied_after_percentile_loads():
    html = _load_stats_template()

    assert "let latestPercentileDisplay = '';" in html
    assert "function applyCurrentDistributionHighlight()" in html
    assert "applyCurrentDistributionHighlight();" in html
    assert "tr.dataset.percentile = String(row.percentile || '').trim();" in html
    assert "row.classList.toggle('current-rank-row', row.dataset.percentile === currentPercentile);" in html



def test_insights_dates_stay_english_on_a_phone_set_to_another_language():
    # A zh-CN phone turned "Nov 1, 2025" into "2025年11月1日" inside an English sentence
    html = _load_stats_template()

    assert "toLocaleDateString(undefined" not in html
    assert "toLocaleDateString()" not in html
