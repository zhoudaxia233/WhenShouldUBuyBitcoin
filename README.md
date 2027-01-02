# When Should U Buy Bitcoin?

[Today](https://btc.daxia.io/analysis/) · [Charts](https://btc.daxia.io/analysis/#charts) · [Backtest](https://btc.daxia.io/analysis/#backtest)

How does Bitcoin’s price compare with past market lows? Would buying more when Bitcoin looked cheap have beaten regular dollar-cost averaging (DCA)?

## Read today’s signal

**Today** flags the buy zone when **at least 4 of 6 price indicators** fall below their thresholds. The chart shows how each reading compares with the bear market lows of 2015, 2018 and 2022 and the March 2020 crash.

All six readings depend on Bitcoin’s price, so they can move together. Even if all six qualify, the price can still fall. Macro and on-chain data provide context and don’t count toward the signal.

## Test a buying strategy

In **Backtest**, pick a date range and a monthly budget. Run **Daily DCA** first, then use the same dates and budget for **Monthly DCA** or a strategy that adjusts purchases using the AHR999 valuation indicator.

Check how much cash went unspent. The example at the top of the page shows how letting unused funds carry over to later months changed which strategy won.

## Run the dashboard locally

Install Python 3.12+ and Poetry, then run these commands from the repository root.

```bash
poetry install
poetry run python main.py
poetry run python -m http.server 8000 --bind 127.0.0.1 --directory docs
```

Open [the local dashboard](http://127.0.0.1:8000/). Select **Refresh** to fetch the latest BTC price. Rerun `poetry run python main.py` to refresh historical data and charts.

The public dashboard never places orders. The optional [SatsFlow service](DEPLOYMENT.md) can simulate scheduled purchases or place real orders on Binance.

## Track a separate Bitcoin holding in SatsFlow

Sign in and click **+** beside **Portfolio**. On a phone, choose **More → Set up watch-only**. Enter the total invested in EUR or USD and the BTC held, then select **Save**.

Open **Watch-only** from the sidebar or **More** to compare the BTC price with your average cost and see market value and unrealized profit or loss. The view starts in USD and remembers your USD or EUR selection in this browser. USD prices use BTC/USDC. **Invested** always shows the original amount first. If you switch currencies, the estimate in parentheses and the converted average cost use the latest available ECB rate.

Use **Edit** to update the totals or remove the holding. It stays out of your wallet balances, stats and orders.
