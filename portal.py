"""Presentation layer for the T Capital portal (Streamlit).

Calculations come from app.py (strategy cells of the notebook); trade history
logic lives in activity.py. Team photos: drop <photo>.jpg (or .png/.webp) into assets/team/.
The two logins are one-click demo roles, not authentication.
"""
import base64
import calendar
from html import escape
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from activity import rebalance_history
from fund_analytics import CRISES, calendar_returns, monthly_grid, crisis_summary


# "photo" is the file name (without extension) looked up in assets/team/; missing files show a placeholder.
TEAM = [
    {"name": "Nils Andreas Cuypers", "initials": "NC", "photo": "nils", "student_id": "78681"},
    {"name": "Michelle de Kock", "initials": "MD", "photo": "michelle", "student_id": "79818"},
    {"name": "Hanna Kiss", "initials": "HK", "photo": "hanna", "student_id": "78909"},
    {"name": "Felix Michele Mellino", "initials": "FM", "photo": "felix", "student_id": "79820"},
    {"name": "Niklas Peter", "initials": "NP", "photo": "niklas", "student_id": "78399"},
    {"name": "Leif Plötzky", "initials": "LP", "photo": "leif", "student_id": "78151"},
]
PHOTO_TYPES = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".webp": "webp"}
ROOT = Path(__file__).resolve().parent
ACCENT = "#F26B3A"
BENCH = "#77777A"  # the benchmark is context, so it stays neutral; the accent belongs to the strategy
UP, DOWN = "#2F7D57", "#B8473B"  # status hues fitted to the ink/orange palette
SERIES = {"Strategy": ACCENT, "Fixed-weight benchmark": BENCH}
ASSETS = {  # ticker -> name, role, colour
    "AGG": ("US Aggregate Bonds", "Core", "#3F3F46"),
    "SPY": ("S&P 500", "Satellite", ACCENT),
    "GLD": ("Gold", "Satellite", "#D9A93A"),
    "DBC": ("Commodities", "Satellite", "#5B7A99"),
    "TBILL": ("3M US T-Bills", "Cash", "#CFCFCB"),
}
PAGES = ["Overview", "Scenarios", "Investment Approach", "Performance", "Fund Insights", "Crisis Analysis",
         "Monte Carlo", "Trade History", "Team Overview"]
LABELS = {"Team Overview": "Team"}


def html(value):
    st.html(value)


def set_role(role):
    st.session_state.portal_role = role
    st.session_state.portal_page = "Overview"
    st.session_state.pop("scenario_assumptions", None)


def styles():
    html(f"<style>{(ROOT / 'assets' / 'portal.css').read_text(encoding='utf-8')}</style>")


def brand():
    html('<div class="brand"><span class="brand-mark">T</span>'
         '<span>T Capital<small>Core–satellite model portfolio</small></span></div>')


def footer():
    html('<div class="foot"><span>T Capital, group T, 2270 Financial Modeling, Nova SBE</span>'
         '<span>Historical backtest, not investment advice</span></div>')


def heading(title, lead=""):
    lead_html = f'<p class="lead">{escape(lead)}</p>' if lead else ""
    html(f'<div><h1 class="page-title">{escape(title)}</h1>{lead_html}</div><div class="gap sm"></div>')


def split_bar(core):
    """The core/satellite split: ink for the bond core, orange for the satellite."""
    return f'<div class="split" role="img" aria-label="{core:.0%} core, {1 - core:.0%} satellite">' \
           f'<span style="width:{core:.2%}"></span></div>'


def cards(items, cols=3):
    body = "".join(f'<div class="card"><h4>{escape(t)}</h4><p>{escape(p)}</p></div>' for t, p in items)
    html(f'<div class="grid" style="--cols:{cols}">{body}</div>')


# --- landing ------------------------------------------------------------------
def landing():
    brand()
    html('''<div class="gap"></div><div>
      <h1 class="display">A bond core that stays invested, and a satellite that steps aside when trends turn.</h1>
      <p class="lead">60% in US aggregate bonds. 40% across US equities, gold and commodities, each held
      only while its price is above its 8-month average; otherwise that share earns the T-bill rate.
      Rebalanced at every month-end.</p></div><div class="gap"></div>''')
    investor, manager = st.columns(2, gap="medium")
    with investor, st.container(key="login_investor", height="stretch", vertical_alignment="distribute"):
        html('<div class="label">Investor</div><h3 style="font-weight:400;margin:.5rem 0">'
             'See what the portfolio returned and test your own assumptions.</h3>')
        st.button("Log in as investor", key="enter_investor", type="primary", width="stretch",
                  on_click=set_role, args=("Investor",))
    with manager, st.container(key="login_manager", height="stretch", vertical_alignment="distribute"):
        html('<div class="label">Investment manager</div><h3 style="font-weight:400;margin:.5rem 0">'
             'Compare scenarios and review every monthly trade.</h3>')
        st.button("Log in as manager", key="enter_manager", width="stretch",
                  on_click=set_role, args=("Investment Manager",))
    st.caption("Demo access: one click, no password.")
    footer()


# --- shell --------------------------------------------------------------------
def base_assumptions(m):
    return {"core": m.CORE_WEIGHT, "ma": m.MA_MONTHS, "vol": m.VOL_MONTHS, "cost": m.COST_BPS}


def shell(m, role):
    params = st.session_state.get("scenario_assumptions", base_assumptions(m))
    with st.sidebar:
        brand()
        html(f'<div class="role">Signed in as {escape(role.lower())}</div>')
        page = st.radio("Navigation", PAGES, key="portal_page", label_visibility="collapsed",
                        format_func=lambda p: LABELS.get(p, p))
        core = params["core"]
        label = "Base strategy" if params == base_assumptions(m) else "Your scenario"
        html(f'<div class="scenario"><b>{label}</b>{split_bar(core)}</div>')
        st.caption(assumptions_text(params))
        st.button("Log out", key="logout", on_click=set_role, args=(None,), width="stretch")
    return page, params


# --- data ---------------------------------------------------------------------
@st.cache_data(ttl=24 * 3600, show_spinner=False)
def load_data(_model):
    return _model.download_data(_model.DOWNLOAD_START, _model.BACKTEST_END)


def backtest(m, params):
    """(prices, rf, results, rf_bt, detail) for the scenario, or None after showing the error."""
    try:
        with st.spinner("Running historical backtest…"):
            prices, rf = load_data(m)
            results, rf_bt, _, detail = m.run_all(prices, rf, core_weight=params["core"],
                                                  ma_months=params["ma"], cost_bps=params["cost"],
                                                  vol_months=params["vol"])
    except (ValueError, KeyError, OSError) as exc:
        st.error(f"Data or calculation check failed: {exc}")
        if st.button("Retry"):
            load_data.clear()
            st.rerun()
        return None
    return prices, rf, results, rf_bt, detail


def holdings(detail):
    return detail.filter(like="weight_").rename(columns=lambda c: c.removeprefix("weight_"))


def investment_input(key):
    """Keep the illustrative capital across pages, including Streamlit widget cleanup."""
    def remember():
        st.session_state.investment_capital = st.session_state[key]
    return st.number_input("Initial investment (USD)", min_value=1_000.0,
                           max_value=1_000_000_000_000.0,
                           value=st.session_state.get("investment_capital", 100_000.0),
                           step=10_000.0, key=key, on_change=remember)


def assumptions_text(params):
    return (f"{params['core']:.0%} AGG core, {params['ma']}-month trend, "
            f"{params['vol']}-month sizing, {params['cost']} bps costs")


def scenario_note(m, params):
    label = "Base strategy" if params == base_assumptions(m) else "Your scenario"
    st.caption(f"{label}: {assumptions_text(params)}")


def page_scenario_note(m, params):
    """On content pages, only flag the assumptions when they differ from the base strategy."""
    if params != base_assumptions(m):
        st.caption(f"Showing your scenario: {assumptions_text(params)}. Reset it on the Scenarios page.")


def set_assumptions(params):
    st.session_state.scenario_assumptions = params
    st.session_state.assumption_preset = None
    st.session_state.assumption_core = round(100 * params["core"])
    for name in ("ma", "vol", "cost"):
        st.session_state[f"assumption_{name}"] = params[name]


def apply_assumption_preset(presets):
    selected = st.session_state.assumption_preset
    if selected is not None:
        set_assumptions(presets[selected])


def read_assumptions():
    st.session_state.scenario_assumptions = {
        "core": st.session_state.assumption_core / 100,
        "ma": st.session_state.assumption_ma,
        "vol": st.session_state.assumption_vol,
        "cost": st.session_state.assumption_cost,
    }


def line_chart(data, ylabel, percent=False, colors=None, invert=False):
    if hasattr(data, "to_frame"):
        data = data.to_frame()
    colors = colors or [SERIES.get(c, "#6B6B6B") for c in data.columns]
    fmt = ".1%" if percent else ",.2f"
    if ylabel == "Portfolio value (USD)":
        fmt = "$,.0f"
    chart = interactive_path(data, None, ylabel, fmt, colors,
                             hover_key="month_hover", reverse=invert)
    show_chart(chart)


def show_chart(chart, key=None):
    """Use the same readable type, spacing and white canvas for every chart."""
    # Preserve the plot height when Streamlit fits the chart to its container.
    # Fitting both dimensions also subtracts the legend from the available height.
    if not isinstance(chart, alt.VConcatChart):
        chart = chart.properties(autosize=alt.AutoSizeParams(type="fit-x", contains="padding"))
    chart = chart.configure(
        background="#FFFFFF", padding={"top": 20, "bottom": 14, "left": 4, "right": 12},
        font="Geist, Arial, sans-serif",
    ).configure_view(stroke=None).configure_axis(
        labelFontSize=12, titleFontSize=12, titleFontWeight="normal", titlePadding=14,
        labelPadding=8, domain=False, ticks=False, gridColor="#EFEFEC", labelColor="#62625F",
        titleColor="#62625F", labelLimit=110,
    ).configure_legend(
        orient="top", direction="horizontal", columns=alt.ExprRef(expr="width < 450 ? 1 : 5"),
        labelFontSize=12, labelColor="#454542", labelLimit=300,
        rowPadding=8, columnPadding=20, padding=6, offset=16, symbolStrokeWidth=2,
    ).configure_title(anchor="start", fontSize=14, fontWeight=500, color="#343432", offset=18)
    st.altair_chart(chart, theme=None, width="stretch", key=key)


def interactive_path(data, title, ylabel, fmt, colors, *, hover_key, zoom=None, reverse=False):
    frame = data.rename_axis("Month").reset_index()
    portfolios = list(data.columns)
    date_format = "%b %Y" if data.index[-1] - data.index[0] < pd.Timedelta(days=3 * 365) else "%Y"
    scale = alt.Scale(domain=zoom) if zoom is not None else alt.Scale()
    base = alt.Chart(frame).encode(x=alt.X("Month:T", title=None, scale=scale,
                                           axis=alt.Axis(format=date_format, tickCount=4, labelOverlap="greedy")))
    lines = base.transform_fold(portfolios, as_=["Portfolio", "Value"]).mark_line(
        clip=True, strokeWidth=2
    ).encode(
        y=alt.Y("Value:Q", title=ylabel, axis=alt.Axis(format="$~s" if fmt.startswith("$") else fmt, tickCount=5),
                scale=alt.Scale(zero=reverse, reverse=reverse)),
        color=alt.Color("Portfolio:N", scale=alt.Scale(domain=portfolios, range=colors),
                        legend=alt.Legend(title=None)),
    )
    nearest = alt.selection_point(name=hover_key, nearest=True, fields=["Month"],
                                  on="pointerover, click", clear="pointerout", empty=False)
    tooltip = [alt.Tooltip("Month:T", title="Month", format="%b %Y")]
    tooltip += [alt.Tooltip(field=name, type="quantitative", title=name, format=fmt) for name in portfolios]
    guide = base.mark_rule(clip=True, color="#777772").encode(
        opacity=alt.when(nearest).then(alt.value(.65)).otherwise(alt.value(0)), tooltip=tooltip
    ).add_params(nearest)
    chart = (lines + guide).properties(height=310, width="container")
    return chart.properties(title=title) if title else chart


# --- overview -----------------------------------------------------------------
def overview(m, params):
    data = backtest(m, params)
    if data is None:
        heading("Overview")
        return
    prices, _, results, rf_bt, detail = data
    # The page opens with the answer. It follows the amount typed below, so it is the client's own number.
    capital = st.session_state.get("investment_capital", 100_000.0)
    growth = m.cumulative(results).iloc[-1]
    html(f'<div class="answer"><h1 class="display">From {results.index[0]:%B %Y} to {results.index[-1]:%B %Y}, '
         f'${capital:,.0f} became <strong>${capital * growth["Strategy"]:,.0f}</strong>.</h1>'
         f'<p class="lead">The fixed-weight benchmark, holding the same four ETFs, reached '
         f'${capital * growth[m.BENCHMARK]:,.0f}. Both are net of model trading costs, before fees and taxes.</p>'
         f'</div><div class="gap sm"></div>')
    page_scenario_note(m, params)
    table = m.performance_table(results, rf_bt)
    s, b = table.loc["Strategy"], table.loc[m.BENCHMARK]
    c1, c2, c3 = st.columns(3)
    c1.metric("Annualised return", f"{s['Ann. return']:.2%}",
              f"{(s['Ann. return'] - b['Ann. return']) * 100:+.2f} pp vs benchmark")
    c2.metric("Sharpe ratio", f"{s['Sharpe']:.2f}", f"{s['Sharpe'] - b['Sharpe']:+.2f} vs benchmark")
    c3.metric("Maximum drawdown", f"{s['Max drawdown']:.2%}",
              f"{(s['Max drawdown'] - b['Max drawdown']) * 100:+.2f} pp vs benchmark", delta_color="inverse")

    with st.container(key="panel_growth"):
        st.subheader("Growth of your investment")
        capital = investment_input("overview_capital")
        wealth = m.cumulative(results) * capital
        gain = wealth['Strategy'].iloc[-1] - capital
        c1, c2, c3 = st.columns(3)
        c1.metric("Strategy ending value", f"${wealth['Strategy'].iloc[-1]:,.2f}",
                  f"{'-' if gain < 0 else '+'}${abs(gain):,.0f} vs amount invested")
        c2.metric("Benchmark ending value", f"${wealth[m.BENCHMARK].iloc[-1]:,.2f}")
        c3.metric("Compound annual growth (CAGR)", f"{s['CAGR']:.2%}",
                  f"{(s['CAGR'] - b['CAGR']) * 100:+.2f} pp vs benchmark")
        line_chart(wealth, "Portfolio value (USD)")
        st.caption("Historical illustration with one initial investment, no deposits or withdrawals. "
                   "CAGR includes compounding; the annualised return above is 12 × the mean monthly return. "
                   "Taxes, management fees and inflation are excluded. This is not a forecast.")

    positions = holdings(detail)
    signal_date = positions.index[-1] - pd.offsets.MonthEnd(1)
    signals = m.trend_signal(prices[m.SATELLITE], params["ma"]).loc[signal_date]
    rules = [
        (f"{params['core']:.0%} bond core", "AGG, held at a fixed weight."),
        (f"{params['ma']}-month trend filter", "SPY, GLD and DBC are held above their moving average. Inactive shares move to T-bills."),
        ("Risk-balanced satellite", f"Calmer assets receive a larger share, using inverse {params['vol']}-month volatility."),
    ]
    rule_rows = "".join(f'<div><h4>{escape(title)}</h4><p>{escape(text)}</p></div>' for title, text in rules)
    html(f'<div class="overview-details"><section class="allocation-panel">'
         f'<div class="label">Model allocation for {positions.index[-1]:%B %Y}</div>'
         f'{allocation_rows(positions.iloc[-1], signals)}'
         f'<p class="panel-caption">Target weights held for this return month, set from the signal '
         f'on {signal_date:%d %b %Y}.</p>'
         f'</section><section class="rules-panel">{rule_rows}</section></div>')
    with st.container(key="panel_scenario_entry"):
        summary, action = st.columns([3, 2], vertical_alignment="center")
        summary.markdown("**What if the bond core were larger, or costs higher?**")
        summary.caption("Change one assumption and compare the result with the base strategy and the benchmark.")
        action.button("Open scenarios", key="open_scenarios", width="stretch",
                      on_click=st.session_state.update, args=({"portal_page": "Scenarios"},))


def allocation_rows(latest, signals=None):
    rows = []
    for ticker, (name, role, colour) in ASSETS.items():
        w = float(latest.get(ticker, 0.0))
        if role == "Satellite":
            active = bool(signals[ticker]) if signals is not None else w > 0
            tag = '<span class="trend on">Trend on</span>' if active else '<span class="trend off">Trend off</span>'
        else:
            tag = ""
        label = "CASH" if ticker == "TBILL" else ticker
        text = "#3A3A3A" if ticker == "TBILL" else "#fff"
        rows.append(f'<div class="row"><div class="badge" style="background:{colour};color:{text}">{label}</div>'
                    f'<div class="main"><div class="name">{name}</div><div class="meta">{role}</div>'
                    f'<div class="bar"><div style="width:{w:.1%};background:{colour}">'
                    f'</div></div></div><div class="right"><div class="w">{w:.1%}</div>{tag}</div></div>')
    return f'<div class="rows">{"".join(rows)}</div>'


# --- scenario comparison ------------------------------------------------------
def scenarios_page(m, params):
    heading("Scenarios", "Change one assumption at a time and see what it does to the result.")
    defaults = base_assumptions(m)
    if "assumption_core" not in st.session_state:
        set_assumptions(params)

    with st.container(key="panel_scenario_controls"):
        st.subheader("Portfolio assumptions")
        presets = {"80% bond core": defaults | {"core": .80},
                   "6-month trend": defaults | {"ma": 6},
                   "30 bps costs": defaults | {"cost": 30}}
        picker, reset = st.columns([2, 1], vertical_alignment="bottom")
        picker.selectbox("Try a preset", list(presets), index=None, placeholder="Choose a preset",
                         key="assumption_preset", on_change=apply_assumption_preset, args=(presets,),
                         help="Each preset changes one assumption from the base strategy.")
        reset.button("Reset to base", key="preset_base", on_click=set_assumptions,
                     args=(defaults,), width="stretch")
        left, right = st.columns(2, gap="large")
        left.slider("Bond core in AGG (%)", 0, 100, step=5, key="assumption_core", on_change=read_assumptions,
                    help="The remaining allocation is available for equities, gold, commodities and the cash proxy.")
        right.slider("Trend window (months)", 3, 12, key="assumption_ma", on_change=read_assumptions,
                     help="A satellite is held when its price exceeds this moving average. Shorter windows respond faster.")
        left.slider("Volatility lookback (months)", 3, m.VOL_MONTHS, key="assumption_vol", on_change=read_assumptions,
                    help="Used to size the satellite positions. A shorter window reacts faster to changing volatility. "
                         "The 12-month limit keeps the original backtest start date for every scenario.")
        right.slider("Trading cost (bps)", 0, 50, key="assumption_cost", on_change=read_assumptions,
                     help="Cost for each dollar bought or sold. 10 basis points equal 0.10% of traded value.")
        scenario_note(m, params)

    active = backtest(m, params)
    if active is None:
        return
    base = active if params == defaults else backtest(m, defaults)
    if base is None:
        return
    results, cash = active[2:4]
    comparison = pd.DataFrame({"Base strategy": base[2]["Strategy"], "Your scenario": results["Strategy"],
                               m.BENCHMARK: results[m.BENCHMARK]})
    with st.container(key="panel_scenario_results"):
        left, right = st.columns([3, 2], vertical_alignment="center")
        left.subheader("Compare outcomes")
        left.caption(f"Monthly net returns, {results.index[0]:%b %Y} to {results.index[-1]:%b %Y}")
        with right:
            capital = investment_input("scenario_capital")
        wealth = m.cumulative(comparison) * capital
        percent_rows = ["CAGR", "Max drawdown", "Volatility"]
        metrics = m.performance_table(comparison, cash)[percent_rows].copy()
        metrics["Ending value"] = wealth.iloc[-1]
        metrics["Trading cost (bps)"] = [defaults["cost"], params["cost"], params["cost"]]
        shown = metrics.T.rename_axis("Measure").style.format("{:.2%}", subset=pd.IndexSlice[percent_rows, :])
        shown = shown.format("${:,.0f}", subset=pd.IndexSlice[["Ending value"], :])
        shown = shown.format("{:.0f}", subset=pd.IndexSlice[["Trading cost (bps)"], :])
        st.dataframe(shown, width="stretch")
        st.caption("The base strategy uses the notebook defaults. The monthly rebalanced fixed-weight benchmark "
                   "uses the trading cost selected for your scenario.")
        if params == defaults:
            st.caption("Your settings match the base strategy. Change a slider or choose a preset to see the difference.")
        st.subheader("Growth of your initial investment")
        show_chart(interactive_path(wealth, None, "USD", "$,.0f",
                                    ["#0A0A0A", ACCENT, BENCH], hover_key="scenario_month"), key="scenario_wealth")


# --- performance --------------------------------------------------------------
def performance(m, params):
    heading("Performance", "Every figure is net of model trading costs, against the fixed-weight benchmark.")
    data = backtest(m, params)
    if data is None:
        return
    prices, _, results, rf_bt, detail = data
    page_scenario_note(m, params)
    all_months = results.index.to_list()
    first, last = st.select_slider("Return months", options=all_months, value=(all_months[0], all_months[-1]),
                                   format_func=lambda month: f"{month:%b %Y}", key="performance_period")
    if first == last:
        st.info("Select at least two return months to compare performance.")
        return
    results = results.loc[first:last]
    rf_bt = rf_bt.loc[first:last]
    table = m.performance_table(results, rf_bt)
    pct = ["Ann. return", "CAGR", "Volatility", "Alpha (ann.)", "Tracking error", "Max drawdown"]
    shown = table.T.astype(object)
    for row in shown.index:
        fmt = "{:.2%}" if row in pct else "{:.2f}"
        shown.loc[row] = ["–" if pd.isna(v) else fmt.format(v) for v in table[row]]
    with st.container(key="panel_measures"):
        st.subheader(f"Measures, {results.index[0]:%b %Y} to {results.index[-1]:%b %Y}")
        st.dataframe(shown.rename_axis("Measure"), width="stretch")
        st.caption("Volatility = √12 × std. Sharpe uses excess returns over T-bills. Alpha and beta vs "
                   "the fixed-weight benchmark on excess returns; beta not annualised. Drawdown shown as a positive loss.")
    with st.container(key="panel_performance_paths"):
        st.subheader("Growth and drawdown")
        st.caption("Both portfolios start at USD 100. Drawdowns use the highs reached in the selected period. "
                   "Tap or hover for monthly values. Drag on the bottom timeline to zoom both charts, "
                   "then double-tap or double-click the timeline to reset.")
        wealth = m.cumulative(results) * 100
        drawdowns = m.drawdowns(results).reindex(wealth.index, fill_value=0)
        zoom = alt.selection_interval(name="linked_dates", encodings=["x"])
        colors = [SERIES["Strategy"], SERIES[m.BENCHMARK]]
        growth = interactive_path(wealth, "Portfolio value", None, "$,.0f", colors,
                                  hover_key="growth_month", zoom=zoom)
        loss = interactive_path(drawdowns, "Loss from peak", None, ".1%", colors,
                                hover_key="drawdown_month", zoom=zoom, reverse=True)
        timeline = alt.Chart(wealth.rename_axis("Month").reset_index()).mark_area(
            color="#9A9A96", opacity=.3, tooltip=False
        ).encode(
            x=alt.X("Month:T", title=None, axis=alt.Axis(format="%Y", tickCount=4, labelOverlap="greedy")),
            y=alt.Y("Strategy:Q", axis=None),
        ).properties(height=45, width="container").add_params(zoom)
        chart = alt.vconcat(growth, loss, timeline, spacing=32).resolve_scale(x="independent", y="independent")
        with st.container(key="performance_chart_frame"):
            show_chart(chart, key="performance_paths")
    calendar_section(results)
    with st.container(key="panel_allocation"):
        st.subheader("Allocation history")
        positions = holdings(detail.loc[first:last])
        allocation = positions.rename_axis("Month").reset_index().melt("Month", var_name="Asset", value_name="Weight")
        allocation["Stack order"] = allocation["Asset"].map({asset: i for i, asset in enumerate(positions.columns)})
        chart = alt.Chart(allocation).mark_area().encode(
            x=alt.X("Month:T", title=None, axis=alt.Axis(format="%Y", tickCount=4)),
            y=alt.Y("Weight:Q", title=None, axis=alt.Axis(format=".0%"), stack="zero"),
            order=alt.Order("Stack order:Q", sort="ascending"),
            color=alt.Color("Asset:N", scale=alt.Scale(domain=list(positions.columns),
                            range=[ASSETS[c][2] for c in positions.columns]), legend=alt.Legend(title=None)),
            tooltip=[alt.Tooltip("Month:T", format="%b %Y"), "Asset:N", alt.Tooltip("Weight:Q", format=".1%")],
        ).properties(height=310)
        show_chart(chart)
    with st.container(key="panel_costs"):
        st.subheader("Before and after trading costs")
        gross_net = detail.loc[first:last, ["gross", "net"]].rename(columns={"gross": "Strategy gross", "net": "Strategy"})
        line_chart(m.cumulative(gross_net), "Value of USD 1", colors=[BENCH, ACCENT])
        turnover = detail["turnover"].iloc[1:].loc[first:last]
        st.caption(f"Average monthly turnover in the selected period, excluding the opening purchase: {turnover.mean():.2%}.")
    with st.expander("Data and method"):
        st.write(f"{len(prices)} monthly prices ({prices.index[0]:%b %Y} to {prices.index[-1]:%b %Y}); "
                 f"{len(results)} of {len(all_months)} return months selected.")
        st.caption("Yahoo Finance adjusted closes, converted to month-end. Cash = previous ^IRX yield / 100 / 12 "
                   "(approximation). Signal-close execution is optimistic. Taxes and market impact are not modelled.")
    st.download_button("Download monthly returns", results.to_csv().encode("utf-8"),
                       file_name="monthly_net_returns.csv", mime="text/csv")


# --- investment approach ------------------------------------------------------
def approach_page(m, params):
    heading("Investment approach")
    page_scenario_note(m, params)
    core, satellite = params["core"], 1 - params["core"]
    html(f'''<section class="approach-hero">
      <div><h2>For a USD family office that wants to keep its wealth first and grow it second.</h2>
        <p>A rules-based portfolio. The bond core is held through every month; the satellite
        holds equities, gold and commodities only while each one's trend is up.</p></div>
      <div class="allocation-split">
        <div><strong>{core:.0%}</strong><span>Bond core</span><small>US aggregate bonds (AGG)</small></div>
        <div class="satellite"><strong>{satellite:.0%}</strong><span>Trend-filtered satellite</span>
        <small>SPY, GLD and DBC</small></div>
        {split_bar(core)}
      </div></section>''')
    st.subheader("Four rules, applied at every month-end")
    cards([
        ("Keep a fixed bond core",
         f"{core:.0%} is allocated to AGG at each monthly rebalance. Bonds remain invested even when satellite trends turn off."),
        ("Size the satellite by volatility",
         f"The {satellite:.0%} satellite budget is shared across SPY, GLD and DBC using inverse trailing {params['vol']}-month volatility. Lower volatility receives a larger share."),
        ("Follow the monthly trend",
         f"Each satellite is held only when its month-end adjusted price exceeds its {params['ma']}-month simple moving average. Its inactive share moves to the cash proxy."),
        ("Review once a month",
         f"Month-end signals determine next month's holdings. Model costs of {params['cost']} bps are charged on buys plus sells, including drift corrections."),
    ], cols=2)
    st.subheader("The investment universe")
    universe = pd.DataFrame([
        ("AGG", "US aggregate bonds", "Fixed core", "Income and diversification; exposed to interest-rate and credit risk."),
        ("SPY", "US large-cap equities", "Trend-filtered satellite", "Participation in equity growth; exposed to equity-market losses."),
        ("GLD", "Gold", "Trend-filtered satellite", "A different source of returns; no income and potentially sharp price swings."),
        ("DBC", "Broad commodities", "Trend-filtered satellite", "Commodity exposure; futures and roll effects can affect returns."),
        ("TBILL", "Cash-return proxy", "Inactive satellite allocation", "Previous ^IRX annual yield / 100 / 12; an approximation, not a traded fund."),
    ], columns=["Ticker", "Exposure", "Portfolio role", "What to understand"])
    universe_rows = []
    for ticker, exposure, role, explanation in universe.itertuples(index=False, name=None):
        colour = ASSETS[ticker][2]
        universe_rows.append(
            f'<div class="universe-row" role="row"><div class="universe-asset" role="cell">'
            f'<span class="asset-dot" style="background:{colour}"></span>'
            f'<div><strong>{escape(ticker)}</strong><span>{escape(exposure)}</span></div></div>'
            f'<div class="universe-role" role="cell">{escape(role)}</div>'
            f'<div class="universe-detail" role="cell">{escape(explanation)}</div></div>')
    html('<div class="universe-table" role="table" aria-label="Investment universe">'
         '<div class="universe-head" role="row"><span role="columnheader">Asset</span>'
         '<span role="columnheader">Portfolio role</span><span role="columnheader">What to understand</span></div>'
         + ''.join(universe_rows) + '</div>')
    left, right = st.columns(2, gap="medium")
    with left, st.container(key="panel_approach_process", height="stretch"):
        st.subheader("From observation to allocation")
        st.markdown("**Month-end data → trend and volatility → target weights → next month's return.**")
        st.write("An inactive satellite does not hand its budget to the other risky assets. "
                 "That share stays in the cash proxy until the asset's trend turns positive again.")
        st.caption("The backtest assumes execution at the same close used to observe the signal. "
                   "This is optimistic; a real implementation would need an executable trading schedule.")
    with right, st.container(key="panel_approach_limits", height="stretch"):
        st.subheader("What the approach asks of investors")
        st.write("A long horizon and tolerance for losses. The bond core can fall, trend signals can reverse "
                 "repeatedly, and the strategy can lag during fast market rebounds. Capital is not guaranteed.")
        st.caption("Educational model portfolio, not a live regulated fund. No actual subscriptions, "
                   "NAV, assets under management or management-fee schedule are represented.")


# --- calendar performance -----------------------------------------------------
def calendar_section(results):
    with st.container(key="panel_calendar"):
        st.subheader("Year by year")
        st.write("Compare the compounded net return in each calendar year. This shows when the "
                 "strategy helped and when the benchmark did better.")
        annual = calendar_returns(results)
        bars = annual.rename_axis("Year").reset_index().melt("Year", var_name="Portfolio", value_name="Return")
        bars["Date"] = pd.to_datetime(bars["Year"].str.rstrip("*"), format="%Y")
        chart = alt.Chart(bars).mark_bar(cornerRadiusTopLeft=2, cornerRadiusTopRight=2).encode(
            x=alt.X("Date:T", title=None, timeUnit="year", axis=alt.Axis(format="%Y", tickCount=5)),
            xOffset="Portfolio:N",
            y=alt.Y("Return:Q", title=None, axis=alt.Axis(format=".0%")),
            color=alt.Color("Portfolio:N", scale=alt.Scale(domain=list(annual.columns),
                            range=[SERIES[c] for c in annual.columns]), legend=alt.Legend(title=None)),
            tooltip=["Year:N", "Portfolio:N", alt.Tooltip("Return:Q", format="+.2%")],
        ).properties(height=280)
        show_chart(chart)
        st.caption("* Partial year: only observed months are compounded, without annualisation. "
                   f"Sample: {results.index[0]:%b %Y}–{results.index[-1]:%b %Y}.")
        with st.expander("View annual return table"):
            st.dataframe(annual.style.format("{:+.2%}"), width="stretch")
        st.download_button("Download annual returns", annual.to_csv().encode("utf-8"),
                           "annual_net_returns.csv", "text/csv", key="annual_download")
    with st.container(key="panel_heatmap"):
        st.subheader("Month by month")
        portfolio = st.selectbox("Heatmap portfolio", results.columns, key="heatmap_portfolio")
        grid = monthly_grid(results[portfolio])
        cells = grid.rename_axis("Year").reset_index().melt("Year", var_name="Month", value_name="Return")
        cells["Month name"] = cells["Month"].map(lambda value: calendar.month_abbr[value])
        limit = max(float(grid.abs().max().max()), .01)
        chart = alt.Chart(cells).mark_rect(cornerRadius=2, stroke="white", strokeWidth=2).encode(
            x=alt.X("Month:O", title=None, axis=alt.Axis(labelAngle=0,
                    labelExpr="(width < 550 ? ['J','F','M','A','M','J','J','A','S','O','N','D'] : "
                              "['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'])[datum.value-1]")),
            y=alt.Y("Year:O", title=None, sort="ascending", axis=alt.Axis(labelLimit=45)),
            color=alt.condition("isValid(datum.Return)", alt.Color("Return:Q", scale=alt.Scale(
                domain=[-limit, 0, limit], range=[DOWN, "#F4F4F2", UP]),
                legend=alt.Legend(title="Monthly return", format=".0%", orient="bottom",
                                  direction="horizontal", gradientLength=200)),
                alt.value("#EDEDEA")),
            tooltip=["Year:O", alt.Tooltip("Month name:N", title="Month"), alt.Tooltip("Return:Q", format="+.2%")],
        ).properties(height=max(320, len(grid) * 25))
        labels = chart.mark_text(fontSize=alt.ExprRef(expr="width >= 650 ? 10 : 0")).encode(
            text=alt.condition("isValid(datum.Return)", alt.Text("Return:Q", format="+.1%"), alt.value("—")),
            color=alt.condition(f"abs(datum.Return) > {limit * .65}", alt.value("white"), alt.value("#343432")),
        )
        show_chart(chart + labels)
        st.caption("Each cell is one month's net return, not an annualised figure. "
                   "Green indicates a gain and red a loss. Tap or hover to read a value. "
                   "Grey cells are outside the sample. Values are also available in the table below.")
        with st.expander("View monthly return table"):
            readable = grid.rename(columns=lambda month: calendar.month_abbr[month])
            st.dataframe(readable.style.format("{:+.2%}", na_rep="—"), width="stretch")


# --- fund insights ------------------------------------------------------------
def insights_page(m, params):
    heading("Fund insights", "What sits inside the portfolio, how the parts move together, "
            "and how its risk changed over time.")
    page_scenario_note(m, params)
    data = backtest(m, params)
    if data is None:
        return
    prices, _, results, _, detail = data
    cards([
        ("Long-term wealth preservation and growth", "USD-based model portfolio with monthly rebalancing; no leverage or short positions."),
        ("Benchmark: 60% AGG, 13.3% each SPY, GLD, DBC", "The same assets at fixed weights, rebalanced monthly, measured over the same dates and with the same cost assumptions."),
        (f"{len(results)} monthly observations", f"{results.index[0]:%b %Y} to {results.index[-1]:%b %Y}. Historical net returns; not a live fund track record."),
    ])
    with st.container(key="panel_assets"):
        st.subheader("How each asset moved on its own")
        st.write("How did each underlying ETF develop over the backtest? All exposures start at 100 "
                 "at the month-end before the first portfolio return.")
        baseline = results.index[0] - pd.offsets.MonthEnd(1)
        sample = prices.loc[baseline:results.index[-1], m.ASSETS]
        line_chart(sample.div(sample.iloc[0]) * 100, "Indexed adjusted price (start = 100)",
                   colors=[ASSETS[c][2] for c in sample.columns])
        st.caption("Standalone adjusted-price histories, without the strategy's weights or transaction costs. "
                   "This chart explains the investment universe; it is not the fund's performance.")
    with st.container(key="panel_correlation"):
        st.subheader("Do the assets move together?")
        st.write("Correlation compares monthly ETF returns. Values near +1 mean they tended to move "
                 "together; values near zero mean a weak linear relationship; negative values mean opposing movements.")
        asset_returns = prices.pct_change().reindex(results.index)[m.ASSETS]
        corr = asset_returns.corr()
        cells = corr.rename_axis("Asset").reset_index().melt("Asset", var_name="Other asset", value_name="Correlation")
        base = alt.Chart(cells).encode(x=alt.X("Other asset:N", title=None, sort=m.ASSETS,
                                              axis=alt.Axis(labelAngle=0)),
                                       y=alt.Y("Asset:N", title=None, sort=m.ASSETS))
        squares = base.mark_rect(cornerRadius=3, stroke="white", strokeWidth=3).encode(
            color=alt.Color("Correlation:Q", scale=alt.Scale(domain=[-1, 0, 1],
                            range=["#3F5F80", "#F4F4F2", "#C2512A"]),
                            legend=alt.Legend(title="Correlation", orient="right", direction="vertical",
                                             gradientLength=alt.ExprRef(expr="height"), padding=0,
                                             titleOrient="right", titleAnchor="middle", titleAlign="center")),
            tooltip=["Asset:N", "Other asset:N", alt.Tooltip("Correlation:Q", format=".2f")])
        labels = base.mark_text(fontSize=13).encode(text=alt.Text("Correlation:Q", format=".2f"),
                      color=alt.condition("abs(datum.Correlation) > 0.6", alt.value("white"), alt.value("#343432")))
        with st.container(key="correlation_chart"):
            show_chart((squares + labels).properties(height=340))
        st.caption("Computed from adjusted monthly ETF returns over the portfolio backtest sample. "
                   "Historical correlations can change, especially during crises; diversification does not guarantee protection.")
    with st.container(key="panel_rolling_risk"):
        st.subheader("Risk changes through time")
        st.write("Trailing 12-month volatility shows how much monthly portfolio returns fluctuated "
                 "in the preceding year. Compare the strategy with the benchmark through calm and stressed markets.")
        rolling = results.rolling(12, min_periods=12).std().dropna() * np.sqrt(12)
        line_chart(rolling, "Annualised 12-month volatility", percent=True)
        st.caption("Sample standard deviation of the last 12 monthly net returns × √12. "
                   "The first point needs a full year of observations. This is realised volatility, not a forecast or a loss limit.")
    with st.container(key="panel_exposure"):
        st.subheader("How much of the satellite stayed invested?")
        st.write("When satellite trends turn off, their budget moves to cash. The chart separates "
                 "the invested satellite from the cash proxy; the fixed AGG core is excluded.")
        positions = holdings(detail)
        exposure = pd.DataFrame({"Invested satellite": positions[m.SATELLITE].sum(axis=1),
                                 "Cash proxy": positions[m.TBILL]})
        line_chart(exposure, "Share of total portfolio", percent=True, colors=[ACCENT, BENCH])
        st.caption(f"Both lines together equal the {1 - params['core']:.0%} satellite budget. "
                   "These are monthly target weights used for returns, rather than intramonth holdings.")
    with st.expander("Model facts and limitations", expanded=False):
        st.write(f"**Data:** Yahoo Finance adjusted ETF closes, sampled at month-end. "
                 f"**Signal:** {params['ma']}-month SMA. **Volatility window:** {m.VOL_MONTHS} months. "
                 f"**Trading costs:** {params['cost']} bps × buys plus sells, including initial investment.")
        st.write("Cash returns approximate the preceding ^IRX quoted annual yield divided by 100 and 12. "
                 "Signals are lagged by one return month; execution at the signal close is optimistic. "
                 "Taxes, management fees, inflation and additional market impact are excluded. "
                 "Asset selection uses hindsight, and this historical sample is not an out-of-sample validation.")


# --- historical crisis analysis ----------------------------------------------
def crisis_page(m, params):
    heading("Crisis analysis", "Three equity sell-offs, the same portfolio rules: how much was lost, "
            "and how long it took to get back.")
    page_scenario_note(m, params)
    data = backtest(m, params)
    if data is None:
        return
    _, _, results, _, _ = data
    name = st.selectbox("Historical crisis", list(CRISES), key="selected_crisis")
    start, end = CRISES[name]
    descriptions = {
        "Financial crisis": "A prolonged equity-market decline. The window follows SPY's October 2007 month-end peak to its February 2009 month-end low.",
        "Covid crash": "A rapid sell-off followed by a fast rebound. The window follows SPY's December 2019 month-end peak to March 2020.",
        "Inflation shock": "A difficult period for both stocks and bonds. The window follows SPY's December 2021 month-end peak to September 2022.",
    }
    st.write(descriptions[name])
    summary = crisis_summary(m, results, start, end)
    if summary.empty:
        st.info("The complete crisis window is not available in this backtest sample.")
        return
    window = results.loc[start:end]
    st.caption(f"Return months: {window.index[0]:%b %Y}–{window.index[-1]:%b %Y}. "
               "Each path starts at 1 at the preceding month-end. All returns are net of model trading costs.")
    left, right = st.columns(2)
    for col, portfolio in zip((left, right), results.columns):
        row = summary.loc[portfolio]
        with col, st.container(key=f"panel_crisis_{portfolio.split()[0]}", height="stretch"):
            st.subheader(portfolio)
            st.metric("Return during crisis", f"{row['Crisis return']:+.2%}")
            st.metric("Maximum drawdown in window", f"{row['Max drawdown']:.2%}")
            if row["Months to recover"] == 0:
                recovery_text = "No recovery needed"
            elif pd.isna(row["Months to recover"]):
                recovery_text = "Not recovered"
            else:
                recovery_text = f"{int(row['Months to recover'])} months"
            st.metric("From crisis low to starting value", recovery_text)
            if pd.notna(row["Recovery date"]) and row["Months to recover"] != 0:
                st.caption(f"Low in {row['Crisis low']:%b %Y}, recovered in {row['Recovery date']:%b %Y}.")
            elif pd.isna(row["Months to recover"]):
                st.caption(f"Below the pre-crisis starting value through {results.index[-1]:%b %Y}.")
    with st.container(key="panel_crisis_path"):
        st.subheader("Inside the crisis")
        line_chart(m.cumulative(window), "Value of USD 1")
        st.caption("A value of 0.80 means USD 1 became USD 0.80. Maximum drawdown measures the "
                   "largest peak-to-trough loss within this window, including the initial value of 1.")
    with st.container(key="panel_recovery_path"):
        st.subheader("The path back")
        # Retain the original start and holdings; do not restart a backtest at the crisis.
        recovery_dates = summary["Recovery date"]
        last_date = (results.index[-1] if recovery_dates.isna().any()
                     else max(window.index[-1], recovery_dates.max()))
        path = m.cumulative(results.loc[start:last_date])
        chart = interactive_path(path, None, "Value of USD 1", ".2f",
                                  [SERIES[c] for c in path.columns], hover_key="recovery_month")
        shading = alt.Chart(pd.DataFrame({"Start": [path.index[0]], "End": [window.index[-1]]})).mark_rect(
            color=ACCENT, opacity=.06).encode(x="Start:T", x2="End:T")
        baseline = alt.Chart(pd.DataFrame({"Value": [1.0]})).mark_rule(
            color="#A7A7A2").encode(y="Value:Q")
        show_chart(shading + baseline + chart)
        st.caption("Shading marks the crisis window and the horizontal line marks the starting value of 1. "
                   "Recovery counts calendar months from each portfolio's "
                   "lowest value inside that window until it first regains its pre-crisis starting value. "
                   "It is not recovery to a later portfolio peak. The search uses all subsequent available returns.")
    st.subheader("Across all three crises")
    comparisons = []
    for crisis, (first, last) in CRISES.items():
        report = crisis_summary(m, results, first, last)
        if not report.empty:
            report = report.reset_index()
            report.insert(0, "Crisis", crisis)
            comparisons.append(report)
    combined = pd.concat(comparisons, ignore_index=True)
    shown = combined[["Crisis", "Portfolio", "Crisis return", "Max drawdown", "Months to recover"]].copy()
    shown["Months to recover"] = shown["Months to recover"].map(
        lambda v: "Not recovered" if pd.isna(v) else ("Not needed" if v == 0 else f"{int(v)}"))
    st.dataframe(shown.style.format({"Crisis return": "{:+.2%}", "Max drawdown": "{:.2%}"}),
                 hide_index=True, width="stretch")
    st.download_button("Download crisis analysis", combined.to_csv(index=False).encode("utf-8"),
                       "historical_crisis_analysis.csv", "text/csv")
    st.caption("Historical windows follow the project's crisis notebook and are defined using SPY month-end peaks "
               "and lows. Monthly observations hide intramonth losses. These selected episodes do not represent "
               "every possible stress scenario or establish future protection.")


# --- Monte Carlo (shared calculations in the master notebook) -----------------
@st.cache_data(show_spinner=False, max_entries=6)
def simulation_data(_model, results, initial, years):
    return _model.monte_carlo(results, initial=initial, years=years)


def simulation_chart(simulation, selected):
    """Pointwise wealth percentiles, with the other portfolio's median for context."""
    band = simulation["bands"][selected]
    other = next(name for name in simulation["bands"] if name != selected)
    color = SERIES.get(selected, ACCENT)
    frame = band.reset_index(drop=True).assign(Year=np.arange(len(band)) / 12)
    frame["Other median"] = simulation["bands"][other]["Median"].to_numpy()
    base = alt.Chart(frame).encode(
        x=alt.X("Year:Q", title="Years from investment", axis=alt.Axis(tickCount=5)),
    )
    outer = base.mark_area(color=color, opacity=.10).encode(y=alt.Y("5th:Q", title=None,
                          axis=alt.Axis(format="$~s")), y2="95th:Q")
    inner = base.mark_area(color=color, opacity=.20).encode(y="25th:Q", y2="75th:Q")
    medians = base.transform_fold(["Median", "Other median"], as_=["Portfolio", "Value"]).mark_line(strokeWidth=2).encode(
        y=alt.Y("Value:Q", title=None, axis=alt.Axis(format="$~s")),
        color=alt.Color("Portfolio:N", scale=alt.Scale(domain=["Median", "Other median"],
                        range=[color, SERIES.get(other, BENCH)]), legend=alt.Legend(title=None,
                        labelExpr=f"datum.label === 'Median' ? '{selected} median' : '{other} median'")),
    )
    initial = alt.Chart(pd.DataFrame({"Value": [simulation["initial"]]})).mark_rule(
        color="#BDBDB8").encode(y="Value:Q")
    nearest = alt.selection_point(name="simulation_year", nearest=True, fields=["Year"],
                                  on="pointerover, click", empty=False)
    guide = base.mark_rule(color="#8B8B87").encode(
        opacity=alt.when(nearest).then(alt.value(.6)).otherwise(alt.value(0)),
        tooltip=[alt.Tooltip("Year:Q", format=".1f"), alt.Tooltip("5th:Q", format="$,.0f"),
                 alt.Tooltip("Median:Q", format="$,.0f"), alt.Tooltip("95th:Q", format="$,.0f"),
                 alt.Tooltip("Other median:Q", format="$,.0f")],
    ).add_params(nearest)
    show_chart((outer + inner + medians + initial + guide).properties(height=310))


def monte_carlo_page(m, params):
    heading("Monte Carlo", "What might your capital be worth in future? 10,000 simulated paths for the "
            "strategy and the benchmark, using the method from Lecture 5.")
    page_scenario_note(m, params)
    data = backtest(m, params)
    if data is None:
        return
    results = data[2]
    with st.container(key="panel_mc_controls"):
        left, right = st.columns(2, gap="large")
        with left:
            capital = investment_input("mc_capital")
        years = right.slider("Investment horizon (years)", 1, 30, 10, key="mc_years",
                             help="One initial investment, with no further deposits or withdrawals.")
        st.caption("10,000 paths, monthly compounding, fixed seed 2270, nominal USD, no deposits or withdrawals.")
    try:
        with st.spinner("Simulating possible wealth paths…"):
            simulation = simulation_data(m, results, capital, years)
    except (ValueError, OverflowError) as exc:
        st.error(f"Simulation check failed: {exc}")
        return

    summary = simulation["summary"]
    strategy = summary.loc["Strategy"]
    html(f'<p class="mc-context">Starting with <strong>${capital:,.0f}</strong> for <strong>{years} '
         f'{"year" if years == 1 else "years"}</strong>. Parameters are estimated from '
         f'<strong>{len(results)} monthly returns</strong>, {results.index[0]:%b %Y} to {results.index[-1]:%b %Y}, '
         'after backtest transaction costs.</p>')
    c1, c2, c3 = st.columns(3)
    c1.metric("Median end wealth", f"${strategy['Median end wealth']:,.0f}",
              help="Half of simulated final values fall below the median and half above it.")
    c2.metric("5th percentile", f"${strategy['5th percentile']:,.0f}",
              help="About 5% of simulated final values fall below this amount. It is not a worst case.")
    c3.metric("End-loss frequency", f"{strategy['Probability of loss']:.2%}",
              help="Fraction of paths whose final nominal wealth is below the initial investment. "
                   "Temporary losses during the investment are not counted by this measure.")
    loss_paths = int(round(strategy["Probability of loss"] * simulation["n_sim"]))
    st.caption(f"Strategy: {loss_paths:,} of {simulation['n_sim']:,} paths ended below "
               "initial capital. Zero simulated losses would not mean that future losses are impossible.")

    with st.container(key="panel_mc_paths"):
        st.subheader("The range of possible outcomes")
        selected = st.radio("Show outcome bands for", list(results.columns), horizontal=True,
                            key="mc_portfolio")
        simulation_chart(simulation, selected)
        band = simulation["bands"][selected]
        st.write(f"**Reading the chart:** after {years} {'year' if years == 1 else 'years'}, "
                 f"the middle 90% of simulated **{selected}** outcomes lie between "
                 f"**${band['5th'].iloc[-1]:,.0f}** and **${band['95th'].iloc[-1]:,.0f}**. "
                 "The darker area contains the middle 50%; the solid line is the median.")
        st.caption("The bands are percentiles at each month, not a guarantee that an entire path stays inside them. "
                   "The second line shows the other portfolio's median; the thin grey line marks your starting capital.")

    with st.container(key="panel_mc_comparison"):
        st.subheader("End wealth, side by side")
        st.write("Compare the full end-wealth distributions, rather than relying on one average.")
        formats = {column: "${:,.0f}" for column in summary.columns if column != "Probability of loss"}
        formats["Probability of loss"] = "{:.2%}"
        labels = {"Median end wealth": "Median", "Mean end wealth": "Mean",
                  "Probability of loss": "Loss frequency"}
        view = summary.rename(columns=labels)
        formats = {labels.get(column, column): fmt for column, fmt in formats.items()}
        st.dataframe(view.style.format(formats), width="stretch")
        st.caption("Mean end wealth can exceed the median because a small number of strong outcomes pull it up. "
                   "The 5th percentile is a downside scenario, not the maximum possible loss. "
                   "Loss means ending below initial capital in nominal USD; inflation is excluded.")

    st.subheader("How we get from history to scenarios")
    cards([
        ("1. Estimate from the backtest", "Measure each portfolio's average monthly net return and "
         "monthly volatility over the same historical sample."),
        ("2. Draw 10,000 possible futures", "Draw normal monthly returns with those fixed parameters. "
         "Compound your capital month by month, following Lecture 5."),
        ("3. Count outcomes and show the spread", "Sort final values to find the percentiles. "
         "Count how many finish below your initial investment to estimate the chance of loss."),
    ])
    with st.expander("See the inputs, formulas and course connection"):
        st.write(f"**Calibration:** {results.index[0]:%b %Y}–{results.index[-1]:%b %Y}, "
                 f"{len(results)} common monthly observations. Changes on the Scenarios page "
                 "rerun the backtest and update these inputs.")
        st.dataframe(simulation["calibration"].style.format("{:.2%}"), width="stretch")
        st.caption("Annualised mean = monthly arithmetic mean × 12; annualised volatility = monthly "
                   "volatility × √12. The mean is not CAGR. Simulation uses monthly inputs directly.")
        st.latex(r"r_{t,p} = \mu_{m,p} + \sigma_{m,p} z_{t,p},\qquad "
                 r"W_{t,p} = W_{t-1,p}(1+r_{t,p})")
        st.write("μ is the historical arithmetic monthly mean; σ is the sample monthly standard deviation "
                 "(ddof = 1); z is a standard normal random shock. Months are independent.")
        st.write(f"**Shared market shocks:** historical strategy–benchmark return correlation is "
                 f"**{simulation['correlation']:.3f}**. For each month we draw independent standard normals "
                 "z₁ and z₂. Strategy uses z₁; benchmark uses ρz₁ + √(1 − ρ²)z₂. "
                 "This preserves their historical same-month correlation in the model. "
                 "It does not model future ETF holdings.")
        st.code('mu = monthly_net_returns.mean()\n'
                'sigma = monthly_net_returns.std(ddof=1)\n'
                '# For each simulated month and each portfolio:\n'
                'monthly_return = mu + sigma * correlated_normal_shock\n'
                'wealth = wealth * (1 + monthly_return)\n'
                '# After the final month:\n'
                'probability_of_loss = (final_wealth < initial_capital).mean()', language="python")
        st.write("**Course connection:** Lecture 5 §5.3, retirement wealth paths and percentile bands; "
                 "§5.5, monthly mean and volatility scaling. We replace regular contributions with one "
                 "initial investment and estimate parameters from our portfolios. The paired shocks are "
                 "an extension of the lecture's single-portfolio example.")
        st.caption("Seed 2270 makes the random draws reproducible. Identical inputs give identical results. "
                   "Costs are already reflected in historical net returns and are not subtracted again.")
    html('<div class="mc-note"><strong>What this model can tell you</strong>'
         '<p>These are scenarios under fixed historical assumptions, not forecasts. We simulate portfolio '
         'returns; we do not rerun the trend filter, future ETF weights or trades. Normal returns can '
         'understate extreme losses; independent months miss volatility clustering and changing regimes. '
         'Historical estimates are uncertain. Inflation, taxes and additional management fees are excluded. '
         'More simulated paths reduce sampling noise, not these modelling limits.</p></div>')

    report = summary.join(simulation["calibration"])
    report["Initial capital USD"] = capital
    report["Horizon years"] = years
    report["Paths"] = simulation["n_sim"]
    report["Seed"] = simulation["seed"]
    report["Historical correlation"] = simulation["correlation"]
    report["Sample start"] = results.index[0].date().isoformat()
    report["Sample end"] = results.index[-1].date().isoformat()
    report["Return model"] = "Normal monthly net returns; independent months; fixed parameters"
    report["Observations"] = len(results)
    report["AGG core weight"] = params["core"]
    report["Trend months"] = params["ma"]
    report["Volatility months"] = params["vol"]
    report["Trading cost bps"] = params["cost"]
    bands = pd.concat(simulation["bands"], names=["Portfolio", "Month"])
    left, right = st.columns(2)
    left.download_button("Download results and assumptions", report.to_csv().encode("utf-8"),
                         file_name="monte_carlo_summary.csv", mime="text/csv")
    right.download_button("Download monthly outcome bands", bands.to_csv().encode("utf-8"),
                          file_name="monte_carlo_bands.csv", mime="text/csv")


# --- trade history (logic in activity.py) ---------------------------------------
def activity_table(data, columns, formats=None):
    """Readable labels for display; values stay numeric for export."""
    view = data[list(columns)].rename(columns=columns)
    formatting = {columns[k]: v for k, v in (formats or {}).items() if k in columns}
    st.dataframe(view.style.format(formatting, na_rep="—"), hide_index=True, width="stretch")


def trade_page(m, params):
    heading("Trade history", "Model trades set by month-end signals; each earns the following month's return.")
    ma_months, vol_months = params["ma"], params["vol"]
    page_scenario_note(m, params)
    data = backtest(m, params)
    if data is None:
        return
    prices, _, _, _, detail = data

    left, right = st.columns([1, 2])
    with left:
        capital = investment_input("history_capital")
    months, decisions = rebalance_history(m, prices, detail, ma_months, capital, vol_months=vol_months)
    first, last = months.signal_date.iloc[0].date(), months.signal_date.iloc[-1].date()
    dates = right.date_input("Signal dates", value=(first, last), min_value=first,
                             max_value=last, key="history_dates")
    if len(dates) != 2:
        st.info("Choose both a start and an end date.")
        return
    start, end = map(pd.Timestamp, dates)
    selected = months.loc[months.signal_date.between(start, end)]
    records = decisions.loc[decisions.signal_date.between(start, end)]
    if selected.empty:
        st.info("No monthly signal dates fall in this range.")
        return
    trades = records.loc[records.action != "Hold"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Rebalances", str(int((selected.event == "Rebalance").sum())))
    c2.metric("Asset trades", f"{len(trades):,}")
    c3.metric("Traded notional (USD)", f"${selected.traded_usd.sum():,.2f}")
    c4.metric("Model costs (USD)", f"${selected.cost_usd.sum():,.2f}")

    st.subheader("Monthly rebalance log")
    date_formats = {"signal_date": "{:%d %b %Y}", "return_month": "{:%b %Y}"}
    money_formats = {c: "${:,.2f}" for c in ("traded_usd", "cost_usd", "opening_value", "closing_value", "trade_usd")}
    activity_table(selected.sort_values("signal_date", ascending=False), {
        "signal_date": "Signal date", "return_month": "Return month", "event": "Activity",
        "assets_traded": "Assets traded", "turnover": "Turnover", "traded_usd": "Traded · USD",
        "cost_usd": "Costs · USD", "net_return": "Month net return", "closing_value": "Month-end value · USD",
    }, date_formats | money_formats | {"turnover": "{:.2%}", "net_return": "{:+.2%}"})

    st.subheader("Inside a rebalance")
    options = selected.signal_date.sort_values(ascending=False).tolist()
    if st.session_state.get("history_month") not in options:
        st.session_state.history_month = options[0]
    chosen = st.selectbox("Signal date", options,
                          format_func=lambda d: f"{d:%d %b %Y} → {(d + pd.offsets.MonthEnd(1)):%b %Y} return",
                          key="history_month")
    event = selected.loc[selected.signal_date == chosen].iloc[0]
    allocation = records.loc[records.signal_date == chosen].copy()
    with st.container(key="panel_rebalance"):
        st.write(f"**{event.event}.** Bought {event.buys:.2%} and sold {event.sells:.2%} of the portfolio, "
                 f"at a cost of ${event.cost_usd:,.2f}. The {event.return_month:%B %Y} return was "
                 f"{event.net_return:+.2%} after costs.")
        activity_table(allocation, {
            "asset": "Asset", "action": "Action", "previous_target": "Previous target",
            "pretrade_weight": "Before trade · drifted", "target_weight": "After trade · target",
            "trade_pp": "Trade · pp", "trade_usd": "Signed trade · USD", "cost_usd": "Cost · USD",
        }, money_formats | {c: "{:.2%}" for c in ("previous_target", "pretrade_weight", "target_weight")}
           | {"trade_pp": "{:+.3f}"})
        activity_table(allocation, {"asset": "Asset", "status": "Rule status", "reason": "Why"})
    with st.expander("Signal inputs"):
        satellites = allocation.loc[allocation.asset.isin(m.SATELLITE)]
        activity_table(satellites, {
            "asset": "Asset", "adjusted_close": "Adjusted close · USD",
            "moving_average": f"{ma_months}-month SMA · USD", "annual_volatility": f"{vol_months}-month volatility",
            "satellite_budget": "Share before trend filter", "status": "Trend status",
        }, {"adjusted_close": "{:,.2f}", "moving_average": "{:,.2f}",
            "annual_volatility": "{:.2%}", "satellite_budget": "{:.2%}"})
        activity_table(allocation, {
            "asset": "Asset", "target_change_pp": "Target change · pp",
            "drift_correction_pp": "Drift correction · pp", "trade_pp": "Total trade · pp",
        }, {c: "{:+.3f}" for c in ("target_change_pp", "drift_correction_pp", "trade_pp")})
        st.caption("Trade = target change + drift correction, in percentage points of portfolio value.")

    st.subheader("Trade ledger")
    left, right = st.columns(2)
    assets = left.multiselect("Assets", allocation.asset.tolist(), default=allocation.asset.tolist(),
                              key="history_assets")
    actions = right.multiselect("Actions", ["Buy", "Sell", "Hold"], default=["Buy", "Sell"],
                                key="history_actions")
    ledger = records.loc[records.asset.isin(assets) & records.action.isin(actions)].sort_values(
        ["signal_date", "asset"], ascending=[False, True])
    if ledger.empty:
        st.info("No records match these filters.")
    else:
        activity_table(ledger, {
            "signal_date": "Signal date", "return_month": "Return month", "asset": "Asset", "action": "Action",
            "pretrade_weight": "Before trade", "target_weight": "Target", "trade_pp": "Trade · pp",
            "trade_usd": "Signed trade · USD", "cost_usd": "Cost · USD", "reason": "Reason",
        }, date_formats | money_formats | {"pretrade_weight": "{:.2%}", "target_weight": "{:.2%}", "trade_pp": "{:+.3f}"})
    left, right = st.columns(2)
    left.download_button("Download trade ledger", ledger.to_csv(index=False).encode("utf-8"),
                         file_name="rebalance_decisions.csv", mime="text/csv", key="download_history_trades")
    right.download_button("Download monthly log", selected.to_csv(index=False).encode("utf-8"),
                          file_name="monthly_rebalances.csv", mime="text/csv", key="download_history_months")
    st.caption("USD amounts are illustrative notionals, not ETF share counts. TBILL is a cash-return proxy, "
               "not a traded security.")


# --- team -----------------------------------------------------------------------
def team_photo(person):
    """Inline the member's photo from assets/team/, or None when no file has been added yet."""
    for suffix, kind in PHOTO_TYPES.items():
        path = ROOT / "assets" / "team" / f"{person['photo']}{suffix}"
        if path.is_file():
            return f"data:image/{kind};base64,{base64.b64encode(path.read_bytes()).decode()}"
    return None


def team_page():
    heading("Team", "Group T, 2270 Financial Modeling, Nova SBE.")
    body = []
    for person in TEAM:
        name = escape(person["name"])
        src = team_photo(person)
        frame = (f'<img src="{src}" alt="{name}">' if src else
                 f'<span class="portrait-empty" aria-hidden="true">{escape(person["initials"])}</span>')
        sid = f'<p>Student ID {escape(str(person["student_id"]))}</p>' if person["student_id"] else ""
        body.append(f'<figure class="member"><div class="portrait">{frame}</div>'
                    f'<figcaption><h4>{name}</h4>{sid}</figcaption></figure>')
    html(f'<div class="team">{"".join(body)}</div>')


def render_app(model):
    st.set_page_config(page_title="T Capital", page_icon="◈", layout="wide",
                       initial_sidebar_state="auto")
    styles()
    role = st.session_state.get("portal_role")
    if role not in ("Investor", "Investment Manager"):
        landing()
        return
    page, params = shell(model, role)
    if page == "Overview":
        overview(model, params)
    elif page == "Scenarios":
        scenarios_page(model, params)
    elif page == "Investment Approach":
        approach_page(model, params)
    elif page == "Performance":
        performance(model, params)
    elif page == "Fund Insights":
        insights_page(model, params)
    elif page == "Crisis Analysis":
        crisis_page(model, params)
    elif page == "Monte Carlo":
        monte_carlo_page(model, params)
    elif page == "Trade History":
        trade_page(model, params)
    else:
        team_page()
    footer()
