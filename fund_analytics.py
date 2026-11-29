"""Presentation analytics for the portal.

The calculations live in the notebook (strategy_backtest.ipynb, "# STRATEGY FUNCTIONS"
cells) so that the submitted notebook reproduces every crisis and calendar number.
This module only re-exports them for portal.py and the tests.
"""
import app as _model

CRISES = _model.CRISES
calendar_returns = _model.calendar_returns
monthly_grid = _model.monthly_grid


def crisis_summary(model, results, start, end):
    """Kept for the portal's call signature; uses the notebook's crisis_summary."""
    return model.crisis_summary(results, start, end)
