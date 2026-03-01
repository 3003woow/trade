from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd

from .market_data import get_daily_snapshot, get_recent_turnover_max, get_tickers_listed_before


@dataclass(frozen=True)
class ScreeningConfig:
    min_turnover: float = 200_000_000_000  # 2,000억
    min_rise_pct: float = 7.0
    max_upper_wick_ratio: float = 0.2
    max_market_cap: float = 10_000_000_000_000  # 10조
    recent_turnover_threshold: float = 200_000_000_000  # 2,000억
    min_listing_years: int = 3


def run_screening(trading_day: date, config: ScreeningConfig) -> pd.DataFrame:
    snapshot = get_daily_snapshot(trading_day)
    if snapshot.empty:
        return snapshot

    old_tickers = get_tickers_listed_before(trading_day, years=config.min_listing_years)
    recent_turnover_max = get_recent_turnover_max(trading_day)

    open_price = snapshot["open_price"].replace(0, pd.NA)
    price_range = (snapshot["high_price"] - snapshot["low_price"]).clip(lower=1)
    snapshot["rise_pct"] = (snapshot["close_price"] / open_price - 1.0) * 100.0
    snapshot["upper_wick_ratio"] = (snapshot["high_price"] - snapshot["close_price"]) / price_range
    snapshot["listed_over_min_years"] = snapshot["ticker"].isin(old_tickers)
    snapshot["recent_turnover_max"] = (
        snapshot["ticker"].map(recent_turnover_max).fillna(0).astype(float)
    )

    filtered = snapshot[
        (snapshot["turnover"] >= config.min_turnover)
        & (snapshot["rise_pct"] >= config.min_rise_pct)
        & (snapshot["close_price"] > snapshot["open_price"])
        & (snapshot["upper_wick_ratio"] <= config.max_upper_wick_ratio)
        & (snapshot["listed_over_min_years"])
        & (snapshot["recent_turnover_max"] >= config.recent_turnover_threshold)
        & (snapshot["market_cap"] <= config.max_market_cap)
    ].copy()

    filtered = filtered.sort_values(by=["turnover", "rise_pct"], ascending=False)
    return filtered.reset_index(drop=True)
