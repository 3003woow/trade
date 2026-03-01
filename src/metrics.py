from __future__ import annotations

from typing import Any

import pandas as pd


def enrich_trades(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df.copy()

    result = df.copy()
    result["entry_date"] = pd.to_datetime(result["entry_date"], errors="coerce")
    result["exit_date"] = pd.to_datetime(result["exit_date"], errors="coerce")

    result["realized"] = result["exit_price"].notna() & result["exit_date"].notna()
    result["pnl"] = (result["exit_price"] - result["entry_price"]) * result["quantity"]
    result.loc[~result["realized"], "pnl"] = 0.0

    result["return_pct"] = ((result["exit_price"] / result["entry_price"]) - 1.0) * 100.0
    result.loc[~result["realized"], "return_pct"] = 0.0

    holding_days = (result["exit_date"] - result["entry_date"]).dt.days
    result["holding_days"] = holding_days.fillna(0).astype(int)
    result.loc[result["holding_days"] < 0, "holding_days"] = 0

    return result


def build_summary(df: pd.DataFrame) -> dict[str, Any]:
    if df.empty:
        return {
            "total_trades": 0,
            "closed_trades": 0,
            "open_trades": 0,
            "total_pnl": 0.0,
            "avg_return_pct": 0.0,
            "win_rate_pct": 0.0,
            "avg_holding_days": 0.0,
            "monthly_pnl": pd.DataFrame(columns=["month", "pnl"]),
        }

    enriched = enrich_trades(df)
    closed = enriched[enriched["realized"]].copy()
    open_trades = len(enriched) - len(closed)

    if closed.empty:
        monthly_pnl = pd.DataFrame(columns=["month", "pnl"])
    else:
        monthly_pnl = (
            closed.assign(month=closed["exit_date"].dt.to_period("M").astype(str))
            .groupby("month", as_index=False)["pnl"]
            .sum()
            .sort_values("month")
        )

    total_pnl = float(closed["pnl"].sum()) if not closed.empty else 0.0
    win_rate = float((closed["pnl"] > 0).mean() * 100.0) if not closed.empty else 0.0
    avg_return = float(closed["return_pct"].mean()) if not closed.empty else 0.0
    avg_holding = float(closed["holding_days"].mean()) if not closed.empty else 0.0

    return {
        "total_trades": int(len(enriched)),
        "closed_trades": int(len(closed)),
        "open_trades": int(open_trades),
        "total_pnl": total_pnl,
        "avg_return_pct": avg_return,
        "win_rate_pct": win_rate,
        "avg_holding_days": avg_holding,
        "monthly_pnl": monthly_pnl,
    }

