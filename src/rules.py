from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd

from .market_data import get_ticker_history


def evaluate_single_ticker(ticker: str, name: str, as_of_date: date) -> dict[str, Any]:
    start_date = as_of_date - timedelta(days=420)
    history = get_ticker_history(ticker=ticker, start_date=start_date, end_date=as_of_date)
    if history.empty or len(history) < 80:
        return {
            "ticker": ticker,
            "name": name,
            "rule_score": 0,
            "grade": "D",
            "close_price": 0.0,
            "ma20": 0.0,
            "ma60": 0.0,
            "turnover": 0.0,
            "turnover_ratio20": 0.0,
            "near_52w_high_pct": 0.0,
            "above_ma20": False,
            "ma20_above_ma60": False,
            "turnover_spike": False,
            "near_52w_high": False,
            "momentum_5d_positive": False,
            "comment": "데이터 부족",
        }

    close = history["close_price"]
    turnover = history["turnover"]

    ma20 = close.rolling(20).mean()
    ma60 = close.rolling(60).mean()
    turnover20 = turnover.rolling(20).mean()
    high_52w = close.rolling(252).max()
    momentum_5d = close.pct_change(5) * 100.0

    latest = history.iloc[-1]
    latest_ma20 = float(ma20.iloc[-1]) if pd.notna(ma20.iloc[-1]) else 0.0
    latest_ma60 = float(ma60.iloc[-1]) if pd.notna(ma60.iloc[-1]) else 0.0
    latest_turnover20 = float(turnover20.iloc[-1]) if pd.notna(turnover20.iloc[-1]) else 0.0
    latest_high_52w = float(high_52w.iloc[-1]) if pd.notna(high_52w.iloc[-1]) else 0.0
    latest_momentum_5d = float(momentum_5d.iloc[-1]) if pd.notna(momentum_5d.iloc[-1]) else 0.0

    cond_above_ma20 = float(latest["close_price"]) > latest_ma20 > 0
    cond_ma20_above_ma60 = latest_ma20 > latest_ma60 > 0
    turnover_ratio20 = float(latest["turnover"]) / latest_turnover20 if latest_turnover20 > 0 else 0.0
    cond_turnover_spike = turnover_ratio20 >= 2.0
    near_52w_high_pct = (
        float(latest["close_price"]) / latest_high_52w * 100.0 if latest_high_52w > 0 else 0.0
    )
    cond_near_52w_high = near_52w_high_pct >= 90.0
    cond_momentum_positive = latest_momentum_5d > 0

    score = 0
    score += 20 if cond_above_ma20 else 0
    score += 20 if cond_ma20_above_ma60 else 0
    score += 20 if cond_turnover_spike else 0
    score += 20 if cond_near_52w_high else 0
    score += 20 if cond_momentum_positive else 0

    grade = "A" if score >= 80 else "B" if score >= 60 else "C" if score >= 40 else "D"
    comment = "우선 관찰" if grade in {"A", "B"} else "관찰 필요"

    return {
        "ticker": ticker,
        "name": name,
        "rule_score": score,
        "grade": grade,
        "close_price": float(latest["close_price"]),
        "ma20": latest_ma20,
        "ma60": latest_ma60,
        "turnover": float(latest["turnover"]),
        "turnover_ratio20": turnover_ratio20,
        "near_52w_high_pct": near_52w_high_pct,
        "above_ma20": cond_above_ma20,
        "ma20_above_ma60": cond_ma20_above_ma60,
        "turnover_spike": cond_turnover_spike,
        "near_52w_high": cond_near_52w_high,
        "momentum_5d_positive": cond_momentum_positive,
        "comment": comment,
    }


def evaluate_screened_candidates(
    screened_df: pd.DataFrame,
    as_of_date: date,
    *,
    top_n: int = 20,
) -> pd.DataFrame:
    if screened_df.empty:
        return pd.DataFrame()

    targets = screened_df.sort_values("turnover", ascending=False).head(top_n)
    rows = []
    for row in targets.itertuples():
        evaluated = evaluate_single_ticker(ticker=row.ticker, name=row.name, as_of_date=as_of_date)
        evaluated["screen_rise_pct"] = float(getattr(row, "rise_pct", 0.0))
        evaluated["screen_turnover"] = float(getattr(row, "turnover", 0.0))
        rows.append(evaluated)

    if not rows:
        return pd.DataFrame()

    result = pd.DataFrame(rows).sort_values(
        by=["rule_score", "screen_turnover"], ascending=[False, False]
    )
    return result.reset_index(drop=True)

