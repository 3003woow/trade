from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

import pandas as pd

from .market_data import get_ticker_history


@dataclass(frozen=True)
class BacktestConfig:
    min_signal_rise_pct: float = 7.0
    max_upper_wick_ratio: float = 0.2
    min_turnover: float = 200_000_000_000  # 2,000억
    entry_delay_days: int = 1
    max_holding_days: int = 5
    stop_loss_pct: float = 4.0
    take_profit_pct: float = 8.0
    fee_rate_pct: float = 0.015  # 편도(%) 수수료 + 세금 가정치


def _prepare_signal_frame(history: pd.DataFrame, config: BacktestConfig) -> pd.DataFrame:
    df = history.copy()
    price_range = (df["high_price"] - df["low_price"]).clip(lower=1)
    open_price = df["open_price"].replace(0, pd.NA)

    df["rise_pct"] = (df["close_price"] / open_price - 1.0) * 100.0
    df["upper_wick_ratio"] = (df["high_price"] - df["close_price"]) / price_range
    df["signal"] = (
        (df["rise_pct"] >= config.min_signal_rise_pct)
        & (df["close_price"] > df["open_price"])
        & (df["upper_wick_ratio"] <= config.max_upper_wick_ratio)
        & (df["turnover"] >= config.min_turnover)
    )
    return df


def run_backtest(
    ticker: str,
    start_date: date,
    end_date: date,
    config: BacktestConfig,
) -> tuple[pd.DataFrame, dict[str, Any], pd.DataFrame]:
    history = get_ticker_history(ticker=ticker, start_date=start_date, end_date=end_date)
    if history.empty:
        empty = pd.DataFrame()
        return empty, _empty_summary(), empty

    frame = _prepare_signal_frame(history, config)
    dates = frame.index.to_list()
    records: list[dict[str, Any]] = []

    i = 0
    while i < len(frame):
        if not bool(frame.iloc[i]["signal"]):
            i += 1
            continue

        entry_idx = i + config.entry_delay_days
        if entry_idx >= len(frame):
            break

        entry_row = frame.iloc[entry_idx]
        entry_price = float(entry_row["open_price"])
        if entry_price <= 0:
            i += 1
            continue

        stop_price = entry_price * (1.0 - config.stop_loss_pct / 100.0)
        take_price = entry_price * (1.0 + config.take_profit_pct / 100.0)

        last_idx = min(entry_idx + config.max_holding_days, len(frame) - 1)
        exit_idx = last_idx
        exit_reason = "기간만료"
        exit_price = float(frame.iloc[last_idx]["close_price"])

        for j in range(entry_idx, last_idx + 1):
            day_low = float(frame.iloc[j]["low_price"])
            day_high = float(frame.iloc[j]["high_price"])
            if day_low <= stop_price:
                exit_idx = j
                exit_reason = "손절"
                exit_price = stop_price
                break
            if day_high >= take_price:
                exit_idx = j
                exit_reason = "익절"
                exit_price = take_price
                break

        gross_return_pct = (exit_price / entry_price - 1.0) * 100.0
        fee_cost = entry_price * (config.fee_rate_pct / 100.0) + exit_price * (
            config.fee_rate_pct / 100.0
        )
        net_return_pct = gross_return_pct - (config.fee_rate_pct * 2.0)
        pnl_per_share = (exit_price - entry_price) - fee_cost
        holding_days = max((dates[exit_idx] - dates[entry_idx]).days, 0)

        records.append(
            {
                "ticker": ticker,
                "signal_date": dates[i],
                "entry_date": dates[entry_idx],
                "exit_date": dates[exit_idx],
                "entry_price": entry_price,
                "exit_price": exit_price,
                "gross_return_pct": gross_return_pct,
                "net_return_pct": net_return_pct,
                "pnl_per_share": pnl_per_share,
                "holding_days": holding_days,
                "exit_reason": exit_reason,
            }
        )

        # 단일 포지션 기준 중복 진입 방지
        i = exit_idx + 1

    trades_df = pd.DataFrame(records)
    summary, equity_curve = summarize_backtest(trades_df)
    return trades_df, summary, equity_curve


def _empty_summary() -> dict[str, Any]:
    return {
        "total_trades": 0,
        "win_rate_pct": 0.0,
        "avg_net_return_pct": 0.0,
        "avg_holding_days": 0.0,
        "cumulative_return_pct": 0.0,
        "max_drawdown_pct": 0.0,
        "profit_factor": 0.0,
    }


def summarize_backtest(trades_df: pd.DataFrame) -> tuple[dict[str, Any], pd.DataFrame]:
    if trades_df.empty:
        return _empty_summary(), pd.DataFrame(columns=["date", "equity", "drawdown_pct"])

    result = trades_df.copy()
    result["entry_date"] = pd.to_datetime(result["entry_date"])
    result["exit_date"] = pd.to_datetime(result["exit_date"])
    result = result.sort_values("exit_date").reset_index(drop=True)

    equity = 1.0
    equity_rows: list[dict[str, Any]] = []
    for row in result.itertuples():
        equity *= 1.0 + float(row.net_return_pct) / 100.0
        equity_rows.append({"date": row.exit_date, "equity": equity})

    equity_df = pd.DataFrame(equity_rows)
    equity_df["peak"] = equity_df["equity"].cummax()
    equity_df["drawdown_pct"] = (equity_df["equity"] / equity_df["peak"] - 1.0) * 100.0

    pos_sum = float(result.loc[result["pnl_per_share"] > 0, "pnl_per_share"].sum())
    neg_sum = float(-result.loc[result["pnl_per_share"] < 0, "pnl_per_share"].sum())
    profit_factor = pos_sum / neg_sum if neg_sum > 0 else 0.0

    summary = {
        "total_trades": int(len(result)),
        "win_rate_pct": float((result["net_return_pct"] > 0).mean() * 100.0),
        "avg_net_return_pct": float(result["net_return_pct"].mean()),
        "avg_holding_days": float(result["holding_days"].mean()),
        "cumulative_return_pct": float((equity_df["equity"].iloc[-1] - 1.0) * 100.0),
        "max_drawdown_pct": float(equity_df["drawdown_pct"].min()),
        "profit_factor": float(profit_factor),
    }
    return summary, equity_df

