from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Iterable

import pandas as pd
from pykrx import stock


KRX_MARKETS = ("KOSPI", "KOSDAQ")


def to_yyyymmdd(target: date | datetime) -> str:
    return target.strftime("%Y%m%d")


def find_latest_trading_date(
    *, base_date: date | None = None, lookback_days: int = 14
) -> date:
    current = base_date or date.today()
    for offset in range(lookback_days + 1):
        candidate = current - timedelta(days=offset)
        df = stock.get_market_ohlcv_by_ticker(to_yyyymmdd(candidate), market="ALL")
        if not df.empty:
            return candidate
    raise ValueError("최근 거래일을 찾을 수 없습니다.")


def get_daily_snapshot(
    trading_day: date, markets: Iterable[str] = KRX_MARKETS
) -> pd.DataFrame:
    ymd = to_yyyymmdd(trading_day)
    frames: list[pd.DataFrame] = []

    for market in markets:
        ohlcv = stock.get_market_ohlcv_by_ticker(ymd, market=market)
        cap = stock.get_market_cap_by_ticker(ymd, market=market)
        if ohlcv.empty or cap.empty:
            continue

        merged = ohlcv.join(cap[["시가총액"]], how="left")
        merged = merged.rename(
            columns={
                "시가": "open_price",
                "고가": "high_price",
                "저가": "low_price",
                "종가": "close_price",
                "거래대금": "turnover",
                "시가총액": "market_cap",
            }
        )
        merged["ticker"] = merged.index
        merged["name"] = [stock.get_market_ticker_name(ticker) for ticker in merged.index]
        frames.append(merged)

    if not frames:
        return pd.DataFrame(
            columns=[
                "ticker",
                "name",
                "open_price",
                "high_price",
                "low_price",
                "close_price",
                "turnover",
                "market_cap",
            ]
        )

    df = pd.concat(frames, ignore_index=True)
    numeric_cols = [
        "open_price",
        "high_price",
        "low_price",
        "close_price",
        "turnover",
        "market_cap",
    ]
    df[numeric_cols] = df[numeric_cols].apply(pd.to_numeric, errors="coerce")
    return df


def get_tickers_listed_before(
    trading_day: date, *, years: int = 3, markets: Iterable[str] = KRX_MARKETS
) -> set[str]:
    old_day = trading_day - timedelta(days=365 * years)
    ymd = to_yyyymmdd(old_day)
    tickers: set[str] = set()
    for market in markets:
        tickers.update(stock.get_market_ticker_list(date=ymd, market=market))
    return tickers


def get_recent_turnover_max(
    trading_day: date,
    *,
    lookback_calendar_days: int = 45,
    markets: Iterable[str] = KRX_MARKETS,
) -> pd.Series:
    start = trading_day - timedelta(days=lookback_calendar_days)
    max_turnover: dict[str, float] = {}

    for day in pd.date_range(start=start, end=trading_day, freq="D"):
        ymd = day.strftime("%Y%m%d")
        for market in markets:
            daily = stock.get_market_ohlcv_by_ticker(ymd, market=market)
            if daily.empty:
                continue
            turnover_series = pd.to_numeric(daily["거래대금"], errors="coerce").fillna(0)
            for ticker, turnover in turnover_series.items():
                prev = max_turnover.get(ticker, 0.0)
                if turnover > prev:
                    max_turnover[ticker] = float(turnover)

    return pd.Series(max_turnover, name="recent_turnover_max")


def get_ticker_history(ticker: str, start_date: date, end_date: date) -> pd.DataFrame:
    df = stock.get_market_ohlcv_by_date(
        fromdate=to_yyyymmdd(start_date),
        todate=to_yyyymmdd(end_date),
        ticker=ticker,
    )
    if df.empty:
        return pd.DataFrame(
            columns=[
                "open_price",
                "high_price",
                "low_price",
                "close_price",
                "volume",
                "turnover",
                "change_pct",
                "ticker",
                "name",
            ]
        )

    history = df.rename(
        columns={
            "시가": "open_price",
            "고가": "high_price",
            "저가": "low_price",
            "종가": "close_price",
            "거래량": "volume",
            "거래대금": "turnover",
            "등락률": "change_pct",
        }
    )
    history.index = pd.to_datetime(history.index)
    history = history.sort_index()
    numeric_cols = [
        "open_price",
        "high_price",
        "low_price",
        "close_price",
        "volume",
        "turnover",
        "change_pct",
    ]
    history[numeric_cols] = history[numeric_cols].apply(pd.to_numeric, errors="coerce")
    history["ticker"] = ticker
    history["name"] = stock.get_market_ticker_name(ticker)
    return history
