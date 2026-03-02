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


def _build_filtered_snapshot(trading_day: date, config: ScreeningConfig) -> tuple[pd.DataFrame, pd.DataFrame]:
    snapshot = get_daily_snapshot(trading_day)
    if snapshot.empty:
        return snapshot, pd.DataFrame(columns=["조건", "통과건수"])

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

    conditions: list[tuple[str, pd.Series]] = [
        ("당일 거래대금 하한", snapshot["turnover"] >= config.min_turnover),
        ("양봉 상승률 하한", snapshot["rise_pct"] >= config.min_rise_pct),
        ("양봉 조건(종가>시가)", snapshot["close_price"] > snapshot["open_price"]),
        ("위꼬리 비율 상한", snapshot["upper_wick_ratio"] <= config.max_upper_wick_ratio),
        (f"상장 {config.min_listing_years}년 이상", snapshot["listed_over_min_years"]),
        ("최근 1개월 거래대금 하한", snapshot["recent_turnover_max"] >= config.recent_turnover_threshold),
        ("시가총액 상한", snapshot["market_cap"] <= config.max_market_cap),
    ]

    running_mask = pd.Series(True, index=snapshot.index)
    diagnostic_rows = [{"조건": "전체 유니버스", "통과건수": int(running_mask.sum())}]
    for label, cond in conditions:
        running_mask = running_mask & cond.fillna(False)
        diagnostic_rows.append({"조건": label, "통과건수": int(running_mask.sum())})

    filtered = snapshot[running_mask].copy()

    filtered = filtered.sort_values(by=["turnover", "rise_pct"], ascending=False)
    diagnostic_df = pd.DataFrame(diagnostic_rows)
    return filtered.reset_index(drop=True), diagnostic_df


def run_screening(trading_day: date, config: ScreeningConfig) -> pd.DataFrame:
    filtered, _ = _build_filtered_snapshot(trading_day, config)
    return filtered


def run_screening_with_diagnostics(
    trading_day: date, config: ScreeningConfig
) -> tuple[pd.DataFrame, pd.DataFrame]:
    return _build_filtered_snapshot(trading_day, config)
