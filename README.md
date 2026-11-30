X# FM Group Project

Python project for 2270 Financial Modeling. The notebook follows the course's
sequence: assumptions → API data and checks → signals and weights → lagged
backtest with costs → performance measures → sensitivity → limitations.

## Project team

| Member | Student ID |
|---|---|
| Nils Andreas Cuypers | 78681 |
| Michelle de Kock | 79818 |
| Hanna Kiss | 78909 |
| Felix Michele Mellino | 79820 |
| Niklas Peter | 78399 |
| Leif Plötzky | 78151 |

## Investment rule

The existing group concept is a family office seeking long-term wealth preservation
and growth in USD. The base rule keeps 60% in AGG and allocates a 40% satellite
budget across SPY, GLD and DBC using inverse trailing 12-month volatility.
An asset is held only above its trailing 8-month simple moving average (Faber, 2007,
uses 10 months; the notebook shows 10 and 12 months as a sensitivity check).
Its inactive share goes to the cash proxy; active assets do not absorb that share.

Signals use month-end information and earn the following month's return.
The backtest assumes execution at the signal close, an optimistic assumption
explained in the notebook. Transaction costs are 10 bps times buys plus sells,
measured relative to drifted pretrade weights. Initial turnover is one; final
liquidation is not charged. All portfolios use the same conventions.

Prices start in February 2006. **Backtest returns start in March 2007 and end
in October 2026.** Thirteen prices are needed to estimate twelve monthly returns.
The benchmark is a fixed-weight version of the strategy's own assets: 60% AGG plus
13.33% each in SPY, GLD and DBC, rebalanced monthly with the same costs. It shows
what the rules (inverse-volatility weights and trend filter) add.

Data: Yahoo Finance API via `yfinance`, adjusted daily ETF closes converted to
calendar month-end. Cash return is the preceding `^IRX` annual quoted yield
divided by 100 and 12. This is an approximation, not an investable bill
total-return index. A missing month stops the calculation instead of being filled.

## Historical crisis stress test

Historical stress test on the existing monthly backtest, separate from the Monte
Carlo scenarios below. Crises: the three largest SPY
month-end drawdowns since March 2007.

| Crisis | Window | SPY |
|---|---|---|
| Financial crisis | Oct 2007 – Feb 2009 | −51% |
| Covid crash | Dec 2019 – Mar 2020 | −19% |
| Inflation/rate shock | Dec 2021 – Sep 2022 | −24% |

The portal's **Crisis Analysis** page uses the notebook's return windows:
Nov 2007–Feb 2009, Jan–Mar 2020 and Jan–Sep 2022. The preceding month-end is
the starting value of 1. It compares net returns, local maximum drawdown and
recovery for the strategy and fixed-weight benchmark. Recovery counts months from
the lowest value inside the crisis to the first subsequent return to the
pre-crisis starting value; unrecovered paths are labelled through the sample end.
Month-end observations understate intramonth losses.

## Monte Carlo scenarios

The **Monte Carlo** page follows Lecture 5's wealth simulation: 10,000 paths of
normal monthly portfolio returns, calibrated to the existing backtest after costs.
Default: USD 100,000, 10 years, seed 2270, no contributions or withdrawals. Initial
capital and a 1–30 year horizon are adjustable. Historical mean, sample volatility
and strategy–benchmark correlation are held fixed; months are independent.

The page shows 5th–95th and 25th–75th percentile bands, medians, mean terminal wealth
and the probability of ending below the initial nominal capital. Calibration,
formulas, course connection and model limits are explained on the page. CSV exports
include inputs and summary results, plus monthly bands. Changes on Scenarios update
the underlying backtest and therefore the simulation's calibration.

The calculation lives in section 6 of the master notebook and is loaded by `app.py`,
so the submitted notebook reproduces the default portal calculation. This models
portfolio-level returns, not future ETF prices, trend signals or trades. Normality,
fixed parameters and independent months miss tail events and changing regimes;
inflation, taxes and additional management fees are excluded. A generated return
at or below -100% raises a clear error. Results are model-dependent scenarios.

## Files

| File | Purpose |
|---|---|
| `strategy_backtest.ipynb` | **The master copy.** Submitted notebook; runs on its own in Google Colab |
| `app.py` | Streamlit entry point. Loads the strategy functions straight from the notebook |
| `portal.py`, `assets/portal.css`, `.streamlit/config.toml` | App pages and styling (T Capital portal), including Trade History |
| `activity.py` | Trade History logic: monthly rebalance log, per-asset trade explanations, illustrative USD values |
| `fund_analytics.py` | Calendar compounding, monthly heatmap data and historical crisis/recovery summaries; no investment rules |
| `crisis_analysis.ipynb` | Crisis stress test (2008, Covid, 2022) on the same backtest, imported from `app.py` |
| `tests/` | Small checks of timing, costs, weights and metrics, the app pages, and `test_activity.py` (trade history reconciles with the backtest) |
| `COURSE_ALIGNMENT.md` | How the code maps to the course notebooks |
| `requirements.txt` | Python packages for notebook and app |
| `inputs/course/` | Unchanged course notebooks and slides |

## How the notebook and the app stay in sync

Write all strategy code **in the notebook only**. Every code cell that starts with
`# STRATEGY FUNCTIONS` is read and executed by `app.py` when the app starts, so the
app automatically uses the latest notebook code. Keep those cells free of plots and
`display()`; put analysis and charts in normal cells.

## Run in Google Colab

Open `strategy_backtest.ipynb` in a fresh Colab session and select **Runtime → Run all**.
Internet access for the Yahoo Finance API is required; no other files are needed.

## Run locally

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The app opens on a **T Capital** landing page. **Log in as investor** and **Log in
as manager** are one-click demo navigation without passwords or accounts. After login,
a side navigation shows Overview, Scenarios, Investment Approach, Performance,
Fund Insights, Crisis Analysis, Monte Carlo, Trade History and Team. Both demo roles
can open Scenarios directly from Overview or the navigation. The Team page shows all six members and their student
IDs. To add photos, save one portrait per member in `assets/team/` named `nils`, `michelle`, `hanna`,
`felix`, `niklas` or `leif` (`.jpg`, `.png` or `.webp`); members without a file show their initials.

**Scenarios** lets both roles adjust the AGG core, trend window, satellite volatility
lookback and trading costs. The presets change one assumption from the base strategy
and Reset to base restores the notebook defaults. The comparison shows CAGR, maximum
drawdown, volatility and ending wealth for the base strategy, the active scenario and
the fixed-weight benchmark over the same months. The base strategy uses the original cost
setting. The benchmark uses the active scenario's trading cost, as on the other
pages. The volatility lookback is capped at 12 months so all settings preserve the
March 2007 start date. The active assumptions carry across pages during the demo session.

**Investment Approach** explains the mandate, core/satellite allocation, asset universe,
trend filter, volatility sizing, implementation and limitations without a data download.
**Fund Insights** explains indexed asset paths, monthly return correlations, rolling
12-month volatility and invested satellite vs cash exposure.

**Overview** accepts an illustrative initial investment and shows the strategy and
benchmark ending values, USD wealth paths and CAGR. The initial investment carries
across Overview, Scenarios, Trade History and Monte Carlo. **Performance** filters
results to a selected range of return months. Its value and drawdown charts show
monthly values on hover and share a drag-to-zoom timeline. Calendar-year returns
mark partial years with `*` and the monthly heatmap leaves unobserved months blank.
Annual returns and crisis summaries have CSV exports.

**Trade History** shows the opening allocation and every monthly review: drifted
holdings before the trade, new targets, buys/sells, costs, trend inputs and a short
explanation per asset, with CSV export. Dollar amounts illustrate an initial
investment (USD 100,000 by default); they are model notionals, not broker orders.
The backtest records pretrade weights and trade sizes for this page; this does not
change any returns.

## Submission work still owned by the group

Review all outputs and explain every reported metric for the target client.
Write the investor prospectus: at most seven content pages plus optional cover,
including references and any optional-app evidence. Complete the Moodle group,
members and AI disclosure. The assignment asks instructors to be consulted before
using AI for strategy idea generation or complete solutions; no such approval is
asserted here.

For optional app marks, deploy `app.py` on Streamlit Community Cloud and put both
the accessible app URL and GitHub URL in notebook and prospectus. Source code alone
does not meet that requirement.
Submit only the prospectus PDF and notebook, under 50 MB combined.

## Working together with GitHub Desktop

Each member uses their own clone. Pull current changes, create an individual branch,
review and commit local edits, push and open a pull request for group review.
Keep course originals unchanged and coordinate edits to the notebook.
The repository shares files and commits; it does not share local chats.

Technical references:
[yfinance download API](https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html),
[pandas pct_change](https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.pct_change.html).
