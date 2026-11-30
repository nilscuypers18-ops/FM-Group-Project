"""Exercise the app's actual controls with deterministic data, without an API."""
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
from streamlit.testing.v1 import AppTest
import app as sg


def open_page(app, page):
    return app.radio(key="portal_page").set_value(page).run(timeout=60)


def change_assumptions(app, **settings):
    open_page(app, "Scenarios")
    for name, value in settings.items():
        app.slider(key=f"assumption_{name}").set_value(value)
    return app.run(timeout=60)


class AppChecks(unittest.TestCase):
    def test_controls_recompute_shared_results_and_handle_data_failure(self):
        dates = pd.bdate_range(sg.DOWNLOAD_START, sg.BACKTEST_END)
        rng = np.random.default_rng(2270)
        raw = pd.DataFrame(100 * np.cumprod(1 + rng.normal(.0002, .008, (len(dates), 4)), axis=0),
                           index=dates, columns=sg.ASSETS)
        raw[sg.RF_TICKER] = 3.0
        with patch("yfinance.download", return_value=pd.concat({"Close": raw}, axis=1)):
            prices, rf = sg.download_data()
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"))
            app.run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            app.button(key="enter_manager").click().run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            expected = sg.performance_table(*sg.run_all(prices, rf)[:2]).loc["Strategy"]
            self.assertEqual(app.metric[0].value, f"{expected['Ann. return']:.2%}")
            change_assumptions(app, ma=12, core=80, cost=25, vol=6)
            self.assertEqual(len(app.exception), 0)
            comparison = app.dataframe[0].value.T
            base_results, base_cash = sg.run_all(prices, rf)[:2]
            active_results, active_cash = sg.run_all(prices, rf, .8, 12, 25, vol_months=6)[:2]
            self.assertFalse(active_results["Strategy"].equals(sg.run_all(prices, rf, .8, 12, 25)[0]["Strategy"]))
            expected = sg.performance_table(active_results, active_cash).loc["Strategy"]
            self.assertAlmostEqual(comparison.loc["Your scenario", "CAGR"], expected["CAGR"])
            self.assertAlmostEqual(comparison.loc["Base strategy", "CAGR"],
                                   sg.performance_table(base_results, base_cash).loc["Strategy", "CAGR"])
            self.assertEqual(comparison["Trading cost (bps)"].tolist(), [10, 25, 25])
            np.testing.assert_allclose(comparison["Ending value"],
                                       sg.cumulative(active_results.assign(Base=base_results["Strategy"]))
                                       .iloc[-1][["Base", "Strategy", sg.BENCHMARK]] * 100_000)
            open_page(app, "Overview")
            self.assertEqual(app.metric[0].value, f"{expected['Ann. return']:.2%}")
            self.assertEqual(app.metric[2].value, f"{expected['Max drawdown']:.2%}")
            for core in [0, 100]:
                change_assumptions(app, core=core)
                open_page(app, "Overview")
                self.assertEqual(len(app.exception), 0)
            # Deferred chart sections must also render when opened.
            for section in ("details_allocation", "details_costs"):
                app.session_state[section] = True
            app.run(timeout=60)
            self.assertEqual(len(app.exception), 0)
        # A new session with no cache must expose the source error to the user.
        import streamlit as st
        st.cache_data.clear()
        with patch("yfinance.download", side_effect=ValueError("API test failure")):
            failed = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"))
            failed.run(timeout=60)
            failed.button(key="enter_investor").click().run(timeout=60)
            self.assertEqual(len(failed.exception), 0)
            self.assertIn("API test failure", failed.error[0].value)

    def test_portals_navigation_and_investor_defaults(self):
        import streamlit as st
        st.cache_data.clear()
        dates = pd.bdate_range(sg.DOWNLOAD_START, sg.BACKTEST_END)
        rng = np.random.default_rng(2270)
        raw = pd.DataFrame(100 * np.cumprod(1 + rng.normal(.0002, .008, (len(dates), 4)), axis=0),
                           index=dates, columns=sg.ASSETS)
        raw[sg.RF_TICKER] = 3.0
        with patch("yfinance.download", return_value=pd.concat({"Close": raw}, axis=1)) as download:
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"))
            app.run(timeout=60)
            download.assert_not_called()
            self.assertEqual(len(app.text_input), 0)
            app.button(key="enter_manager").click().run(timeout=60)
            change_assumptions(app, core=80)
            app.radio(key="portal_page").set_value("Team Overview").run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(len(app.metric), 0)
            self.assertTrue(any("Nils Andreas Cuypers" in item.value for item in app.get("html")))
            app.radio(key="portal_page").set_value("Trade History").run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            self.assertTrue(any("80% AGG core" in item.value for item in app.caption))
            self.assertTrue(any("Monthly rebalance log" in item.value for item in app.subheader))
            self.assertGreater(len(app.dataframe), 4)
            app.button(key="logout").click().run(timeout=60)
            app.button(key="enter_investor").click().run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            prices, rf = sg.download_data()
            expected = sg.performance_table(*sg.run_all(prices, rf)[:2]).loc["Strategy"]
            self.assertEqual(app.metric[0].value, f"{expected['Ann. return']:.2%}")
            app.button(key="open_scenarios").click().run(timeout=60)
            self.assertEqual(app.radio(key="portal_page").value, "Scenarios")
            self.assertEqual(app.slider(key="assumption_core").value, 60)
            app.selectbox(key="assumption_preset").select("30 bps costs").run(timeout=60)
            self.assertEqual(app.slider(key="assumption_cost").value, 30)
            app.slider(key="assumption_core").set_value(75).run(timeout=60)
            open_page(app, "Overview")
            expected = sg.performance_table(*sg.run_all(prices, rf, core_weight=.75, cost_bps=30)[:2])
            self.assertEqual(app.metric[0].value, f"{expected.loc['Strategy', 'Ann. return']:.2%}")
            open_page(app, "Scenarios")
            self.assertEqual(app.slider(key="assumption_core").value, 75)
            app.button(key="preset_base").click().run(timeout=60)
            self.assertEqual(app.slider(key="assumption_core").value, 60)
            self.assertEqual(app.slider(key="assumption_cost").value, 10)

    def test_informational_pages_work_when_market_data_are_unavailable(self):
        import streamlit as st
        st.cache_data.clear()
        with patch("yfinance.download", side_effect=ValueError("Offline")) as download:
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"))
            app.run(timeout=60)
            app.button(key="enter_investor").click().run(timeout=60)
            self.assertIn("Offline", app.error[0].value)
            calls = download.call_count
            app.radio(key="portal_page").set_value("Team Overview").run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(len(app.error), 0)
            self.assertEqual(download.call_count, calls)
            app.radio(key="portal_page").set_value("Trade History").run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            self.assertIn("Offline", app.error[0].value)
            self.assertEqual(len(app.dataframe), 0)

    def test_trade_history_filters_details_and_manager_scenario(self):
        import streamlit as st
        st.cache_data.clear()
        dates = pd.bdate_range(sg.DOWNLOAD_START, sg.BACKTEST_END)
        rng = np.random.default_rng(2270)
        raw = pd.DataFrame(100 * np.cumprod(1 + rng.normal(.0002, .008, (len(dates), 4)), axis=0),
                           index=dates, columns=sg.ASSETS)
        raw[sg.RF_TICKER] = 3.0
        with patch("yfinance.download", return_value=pd.concat({"Close": raw}, axis=1)):
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"))
            app.run(timeout=60)
            app.button(key="enter_manager").click().run(timeout=60)
            app.radio(key="portal_page").set_value("Trade History").run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(len(app.dataframe[0].value), 236)
            change_assumptions(app, core=100, vol=6)
            open_page(app, "Trade History")
            self.assertEqual(len(app.exception), 0)
            self.assertTrue(any("100% AGG core" in item.value for item in app.caption))
            self.assertTrue(any("6-month volatility" in frame.value for frame in app.dataframe))
            self.assertEqual(app.metric[0].value, "0")
            self.assertEqual(app.metric[1].value, "1")
            # Latest month has no trades, but the review and holdings remain visible.
            self.assertEqual(app.dataframe[0].value.iloc[0]["Activity"], "No trades")
            app.multiselect(key="history_assets").set_value(["SPY"]).run(timeout=60)
            self.assertTrue(any("No records match" in item.value for item in app.info))
            app.multiselect(key="history_actions").set_value(["Hold"]).run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(len(app.dataframe[-1].value), 236)
            app.number_input(key="history_capital").set_value(200_000.).run(timeout=60)
            self.assertEqual(app.metric[2].value, "$200,000.00")
            app.date_input(key="history_dates").set_value((pd.Timestamp("2007-02-28").date(),
                                                           pd.Timestamp("2007-02-28").date())).run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(len(app.dataframe[0].value), 1)
            self.assertEqual(app.dataframe[1].value.loc[0, "Before trade · drifted"], 0)
            app.date_input(key="history_dates").set_value((pd.Timestamp("2007-03-01").date(),
                                                           pd.Timestamp("2007-03-02").date())).run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            self.assertTrue(any("No monthly signal dates" in item.value for item in app.info))
            app.radio(key="portal_page").set_value("Overview").run(timeout=60)
            self.assertTrue(any("100% AGG core" in item.value for item in app.caption))


class FundPagesChecks(unittest.TestCase):
    def test_monte_carlo_inputs_navigation_and_shared_model(self):
        import streamlit as st
        st.cache_data.clear()
        dates = pd.bdate_range(sg.DOWNLOAD_START, sg.BACKTEST_END)
        rng = np.random.default_rng(2270)
        raw = pd.DataFrame(100 * np.cumprod(1 + rng.normal(.0002, .008, (len(dates), 4)), axis=0),
                           index=dates, columns=sg.ASSETS)
        raw[sg.RF_TICKER] = 3.
        with patch("yfinance.download", return_value=pd.concat({"Close": raw}, axis=1)):
            prices, rf = sg.download_data()
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"))
            app.run(timeout=60)
            app.button(key="enter_manager").click().run(timeout=60)
            app.radio(key="portal_page").set_value("Monte Carlo").run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            expected = sg.monte_carlo(sg.run_all(prices, rf)[0])
            self.assertEqual(app.metric[0].value,
                             f"${expected['summary'].loc['Strategy', 'Median end wealth']:,.0f}")
            self.assertEqual(app.metric[2].value,
                             f"{expected['summary'].loc['Strategy', 'Probability of loss']:.2%}")
            app.number_input(key="mc_capital").set_value(200_000.).run(timeout=60)
            expected = sg.monte_carlo(sg.run_all(prices, rf)[0], initial=200_000.)
            self.assertEqual(app.metric[0].value,
                             f"${expected['summary'].loc['Strategy', 'Median end wealth']:,.0f}")
            app.slider(key="mc_years").set_value(1).run(timeout=60)
            app.radio(key="mc_portfolio").set_value(sg.BENCHMARK).run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            self.assertTrue(any("after 1 year," in item.value for item in app.markdown))
            change_assumptions(app, core=100)
            open_page(app, "Monte Carlo")
            self.assertEqual(len(app.exception), 0)
            app.slider(key="mc_years").set_value(1).run(timeout=60)
            expected = sg.monte_carlo(sg.run_all(prices, rf, core_weight=1.)[0], initial=200_000., years=1)
            self.assertEqual(app.metric[0].value,
                             f"${expected['summary'].loc['Strategy', 'Median end wealth']:,.0f}")
            app.slider(key="mc_years").set_value(30).run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            app.radio(key="portal_page").set_value("Overview").run(timeout=60)
            self.assertEqual(app.number_input(key="overview_capital").value, 200_000.)
        st.cache_data.clear()
        with patch("yfinance.download", side_effect=ValueError("Offline")):
            app.radio(key="portal_page").set_value("Monte Carlo").run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            self.assertIn("Offline", app.error[0].value)

    def test_new_pages_controls_and_capital_match_the_existing_backtest(self):
        import streamlit as st
        from fund_analytics import CRISES, crisis_summary
        st.cache_data.clear()
        dates = pd.bdate_range(sg.DOWNLOAD_START, sg.BACKTEST_END)
        rng = np.random.default_rng(2270)
        raw = pd.DataFrame(100 * np.cumprod(1 + rng.normal(.0002, .008, (len(dates), 4)), axis=0),
                           index=dates, columns=sg.ASSETS)
        raw[sg.RF_TICKER] = 3.
        with patch("yfinance.download", return_value=pd.concat({"Close": raw}, axis=1)):
            prices, rf = sg.download_data()
            results = sg.run_all(prices, rf)[0]
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"))
            app.run(timeout=60)
            app.button(key="enter_manager").click().run(timeout=60)
            initial_end = float(app.metric[3].value.replace("$", "").replace(",", ""))
            app.number_input(key="overview_capital").set_value(200_000.).run(timeout=60)
            doubled_end = float(app.metric[3].value.replace("$", "").replace(",", ""))
            self.assertAlmostEqual(doubled_end, initial_end * 2, places=1)
            self.assertAlmostEqual(doubled_end, sg.cumulative(results).Strategy.iloc[-1] * 200_000, places=2)
            app.radio(key="portal_page").set_value("Trade History").run(timeout=60)
            self.assertEqual(app.number_input(key="history_capital").value, 200_000.)
            app.number_input(key="history_capital").set_value(300_000.).run(timeout=60)
            app.radio(key="portal_page").set_value("Overview").run(timeout=60)
            self.assertEqual(app.number_input(key="overview_capital").value, 300_000.)
            app.radio(key="portal_page").set_value("Investment Approach").run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            change_assumptions(app, core=100)
            open_page(app, "Investment Approach")
            self.assertTrue(any("100%" in item.value for item in app.get("html")))
            app.radio(key="portal_page").set_value("Fund Insights").run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(len(app.get("vega_lite_chart")), 4)
            app.radio(key="portal_page").set_value("Performance").run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            app.selectbox(key="heatmap_portfolio").set_value(sg.BENCHMARK).run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            self.assertTrue(any("2026*" in str(frame.value.index) for frame in app.dataframe))
            start, end = pd.Timestamp("2020-01-31"), pd.Timestamp("2020-12-31")
            app.select_slider(key="performance_period").set_value((start, end)).run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            filtered, cash = sg.run_all(prices, rf, core_weight=1.)[:2]
            measured = sg.performance_table(filtered.loc[start:end], cash.loc[start:end])
            table = app.dataframe[0].value
            self.assertEqual(table.loc["Max drawdown", "Strategy"], f"{measured.loc['Strategy', 'Max drawdown']:.2%}")
            self.assertEqual(table.loc["CAGR", "Strategy"], f"{measured.loc['Strategy', 'CAGR']:.2%}")
            app.radio(key="portal_page").set_value("Crisis Analysis").run(timeout=60)
            for name, (start, end) in CRISES.items():
                app.selectbox(key="selected_crisis").set_value(name).run(timeout=60)
                self.assertEqual(len(app.exception), 0)
                expected = crisis_summary(sg, sg.run_all(prices, rf, core_weight=1.)[0], start, end)
                self.assertEqual(app.metric[0].value, f"{expected.loc['Strategy', 'Crisis return']:+.2%}")
                self.assertEqual(app.metric[1].value, f"{expected.loc['Strategy', 'Max drawdown']:.2%}")

    def test_approach_page_works_without_market_data(self):
        import streamlit as st
        st.cache_data.clear()
        with patch("yfinance.download", side_effect=ValueError("Offline")) as download:
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"))
            app.run(timeout=60)
            app.button(key="enter_investor").click().run(timeout=60)
            calls = download.call_count
            app.radio(key="portal_page").set_value("Investment Approach").run(timeout=60)
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(len(app.error), 0)
            self.assertEqual(download.call_count, calls)


if __name__ == "__main__":
    unittest.main()
