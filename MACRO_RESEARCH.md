# Macro Canary evaluation protocol

Frozen before computing outcomes. BTC USD daily closes from the project's local
snapshot through 2026-09-30. Use 2014-01-01 onward for inputs. Develop through
2023-12-31, discard labels crossing the split. Evaluate once from 2024-01-01.
Late series with no development sample are descriptive only. No backfilling,
no imputing BTC, require complete paths. Use a fixed 30-calendar-day grid from
2015-01-01, signal at day end, enter next close, exit 30 days later.
Measure return, peak-to-trough maximum drawdown (negative), and frequency
that entry buys more BTC than equal daily spending over the following 30
closes. Also check 90-day outcomes on every third grid point.

Compare candidate levels and economic changes (90 days for balance sheets,
real yields and dollar, 30 days for spreads), pairwise Spearman correlations,
and incremental 30-day out-of-sample mean absolute error against NFCI alone
and BTC price / trailing 200-day mean alone. Fit ordinary least squares on
matched development dates only, one additional variable at a time, require
24 train and 12 test observations. Compare legacy weights and same-input
equal weights on the available matched history. Check non-overlapping
samples, contiguous time blocks and extra publication delay. No optimization
on the test period. Require consistent gains across baselines, time blocks
and delay sensitivity before suggesting predictive use. Treat multiple
comparisons as exploratory. Keep diagnostic channels by coverage, economic
meaning and non-duplication, independent of forecast performance.

Compare equal cash flows, daily purchases versus one 30-day deferral in
adverse regimes, always settling by period end. Report BTC units, no fees or
interest. No live sizing change based on research results.

## Diagnostic specification fixed after development, before evaluation

The development grid shows little rank overlap between changes in real
yields, Baa spreads and liquidity. SOFR levels closely track real yield
levels. HY lacks development history. Use the sign of real yield change
and Baa spread change as independent directions. Flag Baa above the prior
year's empirical upper quartile separately so elevated but recovering
credit remains visible. This descriptive convention needs 180 known days.
Check expanding liquidity with narrowing spreads independently. Display
the repo premium in bp without a crisis cutoff. Compare deferral on
simultaneously rising yields and widening credit against unconditional DCA.

## Results from the 2026-12-12 snapshot

Use this as a description of financing conditions. The economic proxies
separate several channels that a single score hid. None of the tested
timing rules established an accumulation benefit.

The table reports median holding return and median **within-path maximum**
drawdown. The last column compares investing the whole budget at entry
with investing 1/30 at each of the 30 closes starting at entry. These
are equally funded alternatives for cash already on hand. A 90-day
window uses 90 purchases. The two overlays overlap the main rows.

| 30-day condition | Development n / return | Test n | Return | Drawdown | Worst drawdown | Entry beats daily |
|---|---:|---:|---:|---:|---:|---:|
| Real yield up, Baa flat or narrower | 38 / +5.17% | 12 | −0.40% | −10.35% | −22.07% | 6/12 |
| Both rising | 20 / −2.01% | 7 | +4.32% | −9.10% | −20.14% | 5/7 |
| Real yield down, Baa wider | 21 / +0.08% | 8 | −1.59% | −12.07% | −20.90% | 4/8 |
| Real yield down, Baa flat or narrower | 29 / +7.28% | 5 | +8.90% | −8.52% | −18.57% | 3/5 |
| All, including flat rates | 109 / +3.73% | 32 | +1.88% | −10.00% | −22.07% | 18/32 |
| Falling real yield, elevated Baa | 14 / +3.01% | 3 | +13.18% | −6.91% | −11.90% | 2/3 |
| Liquidity up, Baa narrower | 33 / +8.86% | 9 | −2.30% | −11.66% | −22.07% | 4/9 |

Only ten 90-day test windows matured. The three falling-yield,
widening-spread cases had a median −11.58% return versus +6.14% overall.
No falling-yield, elevated-spread case matured on that grid. Neither
regulatory easing nor an actual credit crisis can be identified from these
proxies. Even a one-basis-point change can flip a direction.

With one USD arriving daily, deferring each dual-tightening purchase once
until the earlier of 30 days or the final close gave these results.

| Dates | Purchases flagged / total | Daily BTC | Delayed BTC | Relative change |
|---|---:|---:|---:|---:|
| 2015–2023 | 725 / 3287 | 2.43779146 | 2.41203819 | −1.056% |
| 2024–2026-09-30 | 176 / 1004 | 0.01324487 | 0.01318372 | −0.462% |
| Continuous | 901 / 4291 | 2.45103633 | 2.42522190 | −1.053% |

Adding seven calendar days of publication delay gave −0.389% in the test
period. Only this deferral policy was tested. The continuous run settles
only at the end. Low early BTC prices dominate its coin count.

### Incremental evidence

Each cell gives the **reduction** in mean absolute error in percentage
points, return / drawdown, relative to the indicated baseline. Positive
values improve fit. Same 32 test dates, 109 development dates with NFCI
and 105 with price trend, except 69 for SOFR and 28 for the premium.
For the long series, NFCI-only errors were 12.54 / 6.33 and price-trend
errors 12.33 / 6.06. The script prints both halves and matched baselines.

| Additional reading | NFCI | Price trend | Use |
|---|---:|---:|---|
| 10Y real yield | +0.35 / +0.45 | +0.08 / +0.87 | Cost level |
| Real yield change | +0.47 / −0.01 | +0.44 / −0.02 | Direction, return gains reverse in second half |
| SOFR | −0.06 / +1.43 | −0.15 / +1.61 | Rate context in research only |
| SOFR minus IORB | −6.88 / −0.14 | −7.90 / −0.82 | Repo premium, poor linear extrapolation |
| Baa spread | +1.06 / −1.55 | +0.90 / −2.23 | Elevated credit flag |
| Baa change | +0.01 / −0.01 | 0.00 / −0.03 | Credit direction |
| Net liquidity change | +0.23 / −0.03 | +0.16 / +0.05 | Separate flow proxy |
| MOVE | −0.79 / −0.30 | −0.69 / +0.19 | Optional Treasury volatility context |
| Broad dollar growth | −0.35 / +0.59 | −0.34 / +0.29 | Context, mixed targets |
| Loan growth | +0.30 / +0.06 | +0.02 / +0.06 | Nominal credit quantity, unstable halves |
| SLOOS | −0.31 / +0.31 | −0.14 / +0.49 | Slow standards context |
| NFCI | baseline | −0.05 / −0.04 | Benchmark only |

Real yield level improved both halves against both benchmarks even after
the extra week. Exploratory 95% paired circular block bootstrap intervals
for its drawdown gain were [0.15, 0.73] against NFCI and [−0.07, 1.77]
against price trend. Both return intervals included zero. These intervals
were added after evaluation (5,000 draws, three adjacent windows, seed
20261212, models held fixed). They omit training uncertainty and multiple
testing. Adjacent windows share endpoints and economic cycles. Small
samples, revised data and one test era preclude a trading claim.

**Redundancy and interpretation.** Development Spearman correlations of
real yield change with Baa change and net liquidity change were −0.03
and −0.25. SOFR versus real yield level went from +0.89 to −0.16. All
nine high-SOFR (≥5%) test readings had negative premiums (−9 to −5 bp).
The absolute rate's drawdown fit is worth following but cannot distinguish
a policy rate from a repo dislocation. MOVE versus NFCI was +0.78 in
test. HY and Baa were +0.49 in levels and +0.71 in changes. HY level and
change correlated +0.34 and −0.07 with returns, +0.22 and approximately
zero with drawdown. No training windows were available for HY.

**Legacy audit.** The approximate replay keeps the old same-date balance
intersection, weekly average TGA and expanding daily ranks with a 180-day
warm-up, using the new time buffers and fixed history start. The original
35/20/20/25 liquidity/SOFR/MOVE/HY mix and equal weights correlated +0.97
on 27 test dates. Their correlations with return were +0.25 and +0.37,
with signed drawdown +0.05 and +0.15. Neither had a training sample.
There is no basis here for the original weights or the 70/30 zones.
The expanding rank includes today and counts ties at the upper end.
It passes prefix tests but ranks carried days repeatedly. It cannot
correct an early release timestamp, a revised input or a moving start.

### Data clock and limitations

All lags and carry limits below are **calendar days**, measured from
observation to assumed availability and then from availability to expiry.
They are conservative modeling choices, not actual historical timestamps.
The chart uses the same clock as the study. BTC prices are never carried.
The latest 31 signal days have no mature 30-day outcome because entry
waits one close. For daily charts the outcomes overlap.

| Series | Lag / carry | Interpretation |
|---|---|---|
| [WALCL](https://fred.stlouisfed.org/series/WALCL), [WDTGAL](https://fred.stlouisfed.org/series/WDTGAL) | 3 / 10 | Both Wednesday stocks in millions |
| [RRPONTSYD](https://fred.stlouisfed.org/series/RRPONTSYD) | 1 / 5 | Daily billions |
| [DFII10](https://fred.stlouisfed.org/series/DFII10) | 2 / 5 | Inflation-indexed Treasury yield |
| [BAA10Y](https://fred.stlouisfed.org/series/BAA10Y), [HY OAS](https://fred.stlouisfed.org/series/BAMLH0A0HYM2) | 3 / 5 | Distinct spreads, no splicing |
| [SOFR](https://www.newyorkfed.org/markets/reference-rates/additional-information-about-reference-rates), [IORB](https://fred.stlouisfed.org/series/IORB) | 5 / 5 | Match the observation date before subtraction, multiply percentage-point difference by 100 |
| [NFCI](https://www.chicagofed.org/research/data/nfci/current-data) | 7 / 10 | Weekly, subject to revisions |
| [DTWEXBGS](https://fred.stlouisfed.org/series/DTWEXBGS) | 10 / 5 | Broad nominal dollar, weekly release |
| [TOTLL](https://fred.stlouisfed.org/series/TOTLL) | 12 / 10 | Commercial bank loans and leases |
| [DRTSCILM](https://fred.stlouisfed.org/series/DRTSCILM) | 100 / 110 | Quarterly net percentage tightening large and mid-market C&I standards |
| [MOVE](https://finance.yahoo.com/quote/%5EMOVE/) | 1 / 5 | Yahoo close via yfinance, optional |

Net liquidity in billions is (WALCL − WDTGAL) / 1000 − RRPONTSYD.
Each leg updates independently after its buffer. The previous
[WTREGEN](https://fred.stlouisfed.org/series/WTREGEN) is a weekly average.
Median absolute difference from the delayed old proxy was $29.8bn in
test. This proxy omits other liabilities and global flows.

After the first run, review identified a [Good Friday publication gap](https://www.newyorkfed.org/markets/opolicy/operating_policy_250328a).
A weekday plus one calendar day allowed Thursday SOFR on Saturday.
The corrected five-day buffer changed premium return MAE gains from
−11.83 / −18.22 to −6.88 / −7.90. Regimes and DCA were unaffected.
No model was selected on this correction. Holiday and exceptional delay
risk remains. No historical vintages were reconstructed. Revisions can
change every retrospective comparison. HY history rolls off after
three years on FRED. Preserve private input snapshots and check provider
rights before redistribution. Vendor interruptions leave gaps.

### Reproduction

Use a private directory with one original FRED graph CSV per ID above
plus WTREGEN, named by ID, and MOVE.csv with Date and MOVE from Yahoo.
For example, the FRED pattern is
`https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFII10`.
Use a BTC CSV with date and close_price. The script prints SHA-256 input
hashes, full correlations, matched counts, errors and sensitivity results.
A new download is a new vintage. The local research snapshot is ignored by Git.

```sh
D=.cache/macro-20261212
PYTHONPATH=src poetry run python scripts/macro_study.py "$D" --btc "$D/btc.csv"
PYTHONPATH=src poetry run python scripts/macro_study.py "$D" --btc "$D/btc.csv" --evaluate
```

The daily generator fetches inputs automatically. New reports use
`Macro Canary` and omit legacy score and stress-count fields. Archived
summaries retain their original semantics. The corrected liquidity series
is excluded from legacy position-sizing thresholds. This can change the
manual add-position preview. The automatic DCA and valuation formulas are
unchanged. For a stronger check, freeze successive releases and repeat the
same evaluation after another 32 complete windows without retuning.
