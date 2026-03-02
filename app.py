from __future__ import annotations

import os
import socket
from datetime import date, datetime, timedelta
from typing import Any

import pandas as pd
import streamlit as st

from src.alerts import (
    build_rule_alert_message,
    build_screening_alert_message,
    send_telegram_message,
)
from src.backtest import BacktestConfig, run_backtest
from src.db import delete_trade, init_db, insert_trade, load_trades, replace_trades
from src.market_data import find_latest_trading_date
from src.metrics import build_summary, enrich_trades
from src.rules import evaluate_screened_candidates
from src.scraper import fetch_broker_reports, fetch_stock_news
from src.screener import ScreeningConfig, run_screening_with_diagnostics


st.set_page_config(page_title="단기 투자 운영 앱 V2", layout="wide")
init_db()


def format_krw(value: float) -> str:
    sign = "-" if value < 0 else ""
    return f"{sign}{abs(value):,.0f}원"


def format_pct(value: float) -> str:
    return f"{value:.2f}%"


def parse_iso_date(value: str | date | None, fallback: date) -> date:
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return datetime.strptime(value, "%Y-%m-%d").date()
        except Exception:
            return fallback
    return fallback


def get_local_ip() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return str(sock.getsockname()[0])
    except Exception:
        return "127.0.0.1"
    finally:
        sock.close()


def get_secret_or_env(key: str) -> str:
    try:
        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return os.getenv(key, "")


@st.cache_data(ttl=3600, show_spinner=False)
def cached_screening(
    trading_day_str: str,
    min_turnover: float,
    min_rise_pct: float,
    max_upper_wick_ratio: float,
    max_market_cap: float,
    recent_turnover_threshold: float,
    min_listing_years: int,
) -> tuple[pd.DataFrame, str, pd.DataFrame, int]:
    trading_day = datetime.strptime(trading_day_str, "%Y-%m-%d").date()
    try:
        resolved_day = find_latest_trading_date(base_date=trading_day)
    except Exception:
        resolved_day = trading_day

    config = ScreeningConfig(
        min_turnover=min_turnover,
        min_rise_pct=min_rise_pct,
        max_upper_wick_ratio=max_upper_wick_ratio,
        max_market_cap=max_market_cap,
        recent_turnover_threshold=recent_turnover_threshold,
        min_listing_years=min_listing_years,
    )
    filtered_df, diagnostic_df = run_screening_with_diagnostics(resolved_day, config)
    universe_count = int(diagnostic_df.iloc[0]["통과건수"]) if not diagnostic_df.empty else 0
    return filtered_df, resolved_day.isoformat(), diagnostic_df, universe_count


@st.cache_data(ttl=1800, show_spinner=False)
def cached_fetch_news(ticker: str, limit: int) -> list[dict[str, Any]]:
    return fetch_stock_news(ticker, limit=limit)


@st.cache_data(ttl=1800, show_spinner=False)
def cached_fetch_reports(ticker: str, limit: int) -> list[dict[str, Any]]:
    return fetch_broker_reports(ticker, limit=limit)


@st.cache_data(ttl=1800, show_spinner=False)
def cached_backtest(
    ticker: str,
    start_date_str: str,
    end_date_str: str,
    min_signal_rise_pct: float,
    max_upper_wick_ratio: float,
    min_turnover: float,
    entry_delay_days: int,
    max_holding_days: int,
    stop_loss_pct: float,
    take_profit_pct: float,
    fee_rate_pct: float,
) -> tuple[pd.DataFrame, dict[str, Any], pd.DataFrame]:
    start_date = datetime.strptime(start_date_str, "%Y-%m-%d").date()
    end_date = datetime.strptime(end_date_str, "%Y-%m-%d").date()
    config = BacktestConfig(
        min_signal_rise_pct=min_signal_rise_pct,
        max_upper_wick_ratio=max_upper_wick_ratio,
        min_turnover=min_turnover,
        entry_delay_days=entry_delay_days,
        max_holding_days=max_holding_days,
        stop_loss_pct=stop_loss_pct,
        take_profit_pct=take_profit_pct,
        fee_rate_pct=fee_rate_pct,
    )
    return run_backtest(ticker=ticker, start_date=start_date, end_date=end_date, config=config)


if "screened_df" not in st.session_state:
    st.session_state["screened_df"] = pd.DataFrame()
if "screened_date" not in st.session_state:
    st.session_state["screened_date"] = None
if "screening_diag" not in st.session_state:
    st.session_state["screening_diag"] = pd.DataFrame()
if "screening_universe_count" not in st.session_state:
    st.session_state["screening_universe_count"] = 0
if "screening_executed" not in st.session_state:
    st.session_state["screening_executed"] = False
if "rule_eval_df" not in st.session_state:
    st.session_state["rule_eval_df"] = pd.DataFrame()


st.title("단기 투자 운영 앱 V2")
st.caption("종목 스크리닝 · 뉴스/리포트 · 매매일지 · 성과요약 · 전략백테스트 · 자동평가/알림")

menu = st.sidebar.radio(
    "메뉴",
    [
        "1) 종목 스크리닝",
        "2) 뉴스/증권사 리포트",
        "3) 매매일지",
        "4) 매매 결과 요약",
        "5) 전략 백테스트",
        "6) 자동평가/알림",
        "7) 접속 설정(폰/웹)",
    ],
)

if menu == "1) 종목 스크리닝":
    st.subheader("종목 스크리닝")
    st.write("당일 종가 기준으로 조건을 충족하는 종목을 탐색합니다.")

    try:
        default_day = find_latest_trading_date()
    except Exception:
        default_day = date.today()

    with st.form("screening_form"):
        base_date = st.date_input("기준일", value=default_day)
        col1, col2, col3 = st.columns(3)
        with col1:
            min_turnover = (
                st.number_input("당일 거래대금 하한(억원)", min_value=0, value=2000, step=100) * 100_000_000
            )
            min_rise_pct = st.number_input("양봉 상승률 하한(%)", min_value=0.0, value=7.0, step=0.1)
        with col2:
            max_upper_wick_ratio = st.number_input(
                "위꼬리 비율 상한(0~1)", min_value=0.0, max_value=1.0, value=0.20, step=0.05
            )
            max_market_cap = (
                st.number_input("시가총액 상한(조원)", min_value=0.0, value=10.0, step=0.5)
                * 1_000_000_000_000
            )
        with col3:
            recent_turnover_threshold = (
                st.number_input("최근 1개월 거래대금 하한(억원)", min_value=0, value=2000, step=100)
                * 100_000_000
            )
            min_listing_years = st.number_input("최소 상장 기간(년)", min_value=1, value=3, step=1)

        submitted = st.form_submit_button("스크리닝 실행", use_container_width=True)

    if submitted:
        with st.spinner("KRX 데이터를 조회하고 조건 필터를 적용 중입니다..."):
            df, resolved_day, diagnostic_df, universe_count = cached_screening(
                trading_day_str=base_date.isoformat(),
                min_turnover=float(min_turnover),
                min_rise_pct=float(min_rise_pct),
                max_upper_wick_ratio=float(max_upper_wick_ratio),
                max_market_cap=float(max_market_cap),
                recent_turnover_threshold=float(recent_turnover_threshold),
                min_listing_years=int(min_listing_years),
            )
        st.session_state["screened_df"] = df
        st.session_state["screened_date"] = resolved_day
        st.session_state["screening_diag"] = diagnostic_df
        st.session_state["screening_universe_count"] = universe_count
        st.session_state["screening_executed"] = True
        st.session_state["rule_eval_df"] = pd.DataFrame()

    screened_df = st.session_state["screened_df"]
    diagnostic_df = st.session_state["screening_diag"]
    universe_count = st.session_state["screening_universe_count"]
    executed = st.session_state["screening_executed"]
    if screened_df.empty:
        if not executed:
            st.info("아직 스크리닝 결과가 없습니다. 조건을 확인한 뒤 실행해주세요.")
        elif universe_count == 0:
            st.error(
                "해당 일자에 조회된 종목 데이터가 없습니다. "
                "기준일을 최근 거래일로 변경하거나 잠시 후 다시 시도해주세요."
            )
        else:
            st.warning(
                f"전체 {universe_count}개 종목 중 조건 충족 종목이 0개입니다. "
                "아래 조건별 통과 건수를 보고 조건을 조정해보세요."
            )
            if not diagnostic_df.empty:
                st.dataframe(diagnostic_df, use_container_width=True, hide_index=True)
    else:
        screen_date = st.session_state["screened_date"]
        st.success(f"{screen_date} 기준으로 {len(screened_df)}개 종목이 조건을 충족했습니다.")
        c1, c2 = st.columns(2)
        c1.metric("조건 충족 종목 수", f"{len(screened_df)}개")
        c2.metric("평균 상승률", f"{screened_df['rise_pct'].mean():.2f}%")
        if not diagnostic_df.empty:
            with st.expander("조건별 통과 건수 보기"):
                st.dataframe(diagnostic_df, use_container_width=True, hide_index=True)

        view = screened_df[
            [
                "ticker",
                "name",
                "close_price",
                "rise_pct",
                "upper_wick_ratio",
                "turnover",
                "recent_turnover_max",
                "market_cap",
            ]
        ].rename(
            columns={
                "ticker": "종목코드",
                "name": "종목명",
                "close_price": "종가",
                "rise_pct": "상승률(%)",
                "upper_wick_ratio": "위꼬리비율",
                "turnover": "당일거래대금",
                "recent_turnover_max": "최근1개월최대거래대금",
                "market_cap": "시가총액",
            }
        )
        st.dataframe(view, use_container_width=True, hide_index=True)
        st.download_button(
            "CSV 다운로드",
            data=view.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"screening_{screen_date}.csv",
            mime="text/csv",
        )

elif menu == "2) 뉴스/증권사 리포트":
    st.subheader("스크리닝 종목 뉴스/증권사 리포트")
    screened_df = st.session_state["screened_df"]

    if screened_df.empty:
        st.warning("먼저 스크리닝을 실행해주세요.")
    else:
        ticker_map = {f"{row.ticker} | {row.name}": row.ticker for row in screened_df.itertuples()}
        selected_label = st.selectbox("종목 선택", options=list(ticker_map.keys()))
        selected_ticker = ticker_map[selected_label]
        fetch_limit = st.slider("조회 건수", min_value=5, max_value=30, value=10, step=5)

        if st.button("뉴스/리포트 조회", use_container_width=True):
            col1, col2 = st.columns(2)

            with col1:
                st.markdown("### 뉴스")
                try:
                    news_items = cached_fetch_news(selected_ticker, limit=fetch_limit)
                    if not news_items:
                        st.info("조회된 뉴스가 없습니다.")
                    for item in news_items:
                        st.markdown(
                            f"- [{item['title']}]({item['url']})  \n"
                            f"  출처: {item['source']} | 날짜: {item['published_at']}"
                        )
                except Exception as exc:
                    st.error(f"뉴스 조회 실패: {exc}")

            with col2:
                st.markdown("### 증권사 리포트")
                try:
                    report_items = cached_fetch_reports(selected_ticker, limit=fetch_limit)
                    if not report_items:
                        st.info("조회된 리포트가 없습니다.")
                    for item in report_items:
                        st.markdown(
                            f"- [{item['title']}]({item['url']})  \n"
                            f"  증권사: {item['broker']} | 작성자: {item['researcher']} | 날짜: {item['published_at']}"
                        )
                except Exception as exc:
                    st.error(f"리포트 조회 실패: {exc}")

elif menu == "3) 매매일지":
    st.subheader("매매일지 기록")
    screened_df = st.session_state["screened_df"]
    trade_df = load_trades()

    option_labels = []
    if not screened_df.empty:
        option_labels = [f"{row.ticker} | {row.name}" for row in screened_df.itertuples()]
    selected = st.selectbox("스크리닝 종목에서 선택", options=["직접 입력"] + option_labels)

    default_ticker = ""
    default_name = ""
    if selected != "직접 입력":
        default_ticker, default_name = selected.split(" | ", maxsplit=1)

    with st.form("trade_form"):
        c1, c2 = st.columns(2)
        with c1:
            ticker = st.text_input("종목코드", value=default_ticker, max_chars=6)
            name = st.text_input("종목명", value=default_name)
            entry_date = st.date_input("진입일", value=date.today())
            entry_price = st.number_input("진입가", min_value=0.0, value=0.0, step=10.0)
        with c2:
            has_exit = st.checkbox("청산 완료", value=False)
            exit_date = st.date_input("청산일", value=date.today(), disabled=not has_exit)
            exit_price = st.number_input("청산가", min_value=0.0, value=0.0, step=10.0, disabled=not has_exit)
            quantity = st.number_input("수량", min_value=1.0, value=1.0, step=1.0)

        reason = st.text_area("투자 이유", placeholder="진입 근거를 기록하세요.")
        memo = st.text_area("메모", placeholder="복기할 내용, 실수, 개선점 등")

        save_clicked = st.form_submit_button("매매일지 저장", use_container_width=True)

    if save_clicked:
        if not ticker or not name:
            st.error("종목코드와 종목명을 입력해주세요.")
        elif entry_price <= 0:
            st.error("진입가는 0보다 커야 합니다.")
        elif has_exit and exit_price <= 0:
            st.error("청산가를 입력해주세요.")
        elif not reason.strip():
            st.error("투자 이유를 입력해주세요.")
        else:
            insert_trade(
                {
                    "ticker": ticker.strip(),
                    "name": name.strip(),
                    "entry_date": entry_date.isoformat(),
                    "exit_date": exit_date.isoformat() if has_exit else None,
                    "entry_price": float(entry_price),
                    "exit_price": float(exit_price) if has_exit else None,
                    "quantity": float(quantity),
                    "reason": reason.strip(),
                    "memo": memo.strip(),
                }
            )
            st.success("매매일지를 저장했습니다.")
            st.rerun()

    st.markdown("### 백업/복원")
    backup_col1, backup_col2 = st.columns(2)
    with backup_col1:
        if trade_df.empty:
            st.info("백업할 데이터가 없습니다.")
        else:
            st.download_button(
                "매매일지 CSV 백업",
                data=trade_df.to_csv(index=False).encode("utf-8-sig"),
                file_name=f"trades_backup_{date.today().isoformat()}.csv",
                mime="text/csv",
                use_container_width=True,
            )
    with backup_col2:
        uploaded_csv = st.file_uploader("CSV로 복원", type=["csv"], accept_multiple_files=False)
        if uploaded_csv is not None:
            if st.button("업로드 CSV로 전체 복원", type="primary", use_container_width=True):
                try:
                    imported = pd.read_csv(uploaded_csv)
                    required_cols = [
                        "ticker",
                        "name",
                        "entry_date",
                        "exit_date",
                        "entry_price",
                        "exit_price",
                        "quantity",
                        "reason",
                        "memo",
                    ]
                    missing = [col for col in required_cols if col not in imported.columns]
                    if missing:
                        st.error(f"복원 실패: 필수 컬럼 누락({', '.join(missing)})")
                    else:
                        replaced = replace_trades(imported)
                        st.success(f"복원 완료: {replaced}건")
                        st.rerun()
                except Exception as exc:
                    st.error(f"복원 실패: {exc}")

    st.markdown("### 기록 내역")
    if trade_df.empty:
        st.info("아직 저장된 매매일지가 없습니다.")
    else:
        enriched = enrich_trades(trade_df)
        view = enriched[
            [
                "id",
                "ticker",
                "name",
                "entry_date",
                "exit_date",
                "entry_price",
                "exit_price",
                "quantity",
                "pnl",
                "return_pct",
                "holding_days",
                "reason",
                "memo",
            ]
        ].rename(
            columns={
                "id": "ID",
                "ticker": "종목코드",
                "name": "종목명",
                "entry_date": "진입일",
                "exit_date": "청산일",
                "entry_price": "진입가",
                "exit_price": "청산가",
                "quantity": "수량",
                "pnl": "손익",
                "return_pct": "수익률(%)",
                "holding_days": "보유일",
                "reason": "투자이유",
                "memo": "메모",
            }
        )
        st.dataframe(view, use_container_width=True, hide_index=True)

        remove_col1, remove_col2 = st.columns([3, 1])
        with remove_col1:
            remove_id = st.selectbox("삭제할 기록 ID", options=trade_df["id"].tolist())
        with remove_col2:
            if st.button("기록 삭제", use_container_width=True):
                delete_trade(int(remove_id))
                st.warning(f"ID {remove_id} 기록을 삭제했습니다.")
                st.rerun()

elif menu == "4) 매매 결과 요약":
    st.subheader("매매 결과 요약")
    trade_df = load_trades()
    summary = build_summary(trade_df)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("총 매매 건수", f"{summary['total_trades']}건")
    c2.metric("청산 건수", f"{summary['closed_trades']}건")
    c3.metric("미청산 건수", f"{summary['open_trades']}건")
    c4.metric("누적 실현 손익", format_krw(summary["total_pnl"]))

    c5, c6, c7 = st.columns(3)
    c5.metric("승률", format_pct(summary["win_rate_pct"]))
    c6.metric("평균 수익률", format_pct(summary["avg_return_pct"]))
    c7.metric("평균 보유일", f"{summary['avg_holding_days']:.1f}일")

    monthly_pnl = summary["monthly_pnl"]
    st.markdown("### 월별 손익")
    if monthly_pnl.empty:
        st.info("청산 데이터가 없어 월별 손익을 계산할 수 없습니다.")
    else:
        st.bar_chart(monthly_pnl.set_index("month")[["pnl"]])
        st.dataframe(monthly_pnl.rename(columns={"month": "월", "pnl": "손익"}), hide_index=True)

    st.markdown("### 종목별 실현 손익")
    if trade_df.empty:
        st.info("매매 기록이 없습니다.")
    else:
        enriched = enrich_trades(trade_df)
        realized = enriched[enriched["realized"]]
        if realized.empty:
            st.info("아직 청산된 거래가 없습니다.")
        else:
            ticker_pnl = (
                realized.groupby(["ticker", "name"], as_index=False)["pnl"]
                .sum()
                .sort_values("pnl", ascending=False)
            )
            st.dataframe(
                ticker_pnl.rename(columns={"ticker": "종목코드", "name": "종목명", "pnl": "손익"}),
                use_container_width=True,
                hide_index=True,
            )

elif menu == "5) 전략 백테스트":
    st.subheader("전략 백테스트 (V2)")
    st.write("신호 조건 충족일 다음날 진입 후 익절/손절/기간만료 규칙으로 테스트합니다.")

    screened_df = st.session_state["screened_df"]
    ticker_options = [f"{row.ticker} | {row.name}" for row in screened_df.itertuples()] if not screened_df.empty else []
    source = st.radio("종목 입력 방식", ["스크리닝 결과에서 선택", "직접 입력"], horizontal=True)

    ticker = ""
    if source == "스크리닝 결과에서 선택":
        if not ticker_options:
            st.warning("스크리닝 결과가 없습니다. 먼저 스크리닝을 실행하거나 직접 입력을 사용하세요.")
        else:
            selected_label = st.selectbox("백테스트 종목", ticker_options)
            ticker = selected_label.split(" | ", maxsplit=1)[0]
    else:
        ticker = st.text_input("종목코드 (6자리)", max_chars=6).strip()

    try:
        latest_day = find_latest_trading_date()
    except Exception:
        latest_day = date.today()

    default_start = latest_day - timedelta(days=365)

    with st.form("backtest_form"):
        c1, c2 = st.columns(2)
        with c1:
            bt_start = st.date_input("백테스트 시작일", value=default_start)
            bt_end = st.date_input("백테스트 종료일", value=latest_day)
            min_signal_rise_pct = st.number_input("신호 상승률 하한(%)", min_value=0.0, value=7.0, step=0.1)
            max_upper_wick_ratio = st.number_input(
                "신호 위꼬리 비율 상한", min_value=0.0, max_value=1.0, value=0.20, step=0.05
            )
            min_turnover = (
                st.number_input("신호 거래대금 하한(억원)", min_value=0, value=2000, step=100) * 100_000_000
            )
        with c2:
            entry_delay_days = st.number_input("진입 지연(일)", min_value=1, value=1, step=1)
            max_holding_days = st.number_input("최대 보유일(일)", min_value=1, value=5, step=1)
            stop_loss_pct = st.number_input("손절(%)", min_value=0.1, value=4.0, step=0.1)
            take_profit_pct = st.number_input("익절(%)", min_value=0.1, value=8.0, step=0.1)
            fee_rate_pct = st.number_input("편도 수수료/세금(%)", min_value=0.0, value=0.015, step=0.001)

        run_bt = st.form_submit_button("백테스트 실행", use_container_width=True)

    if run_bt:
        if not ticker:
            st.error("종목코드를 입력해주세요.")
        elif bt_start >= bt_end:
            st.error("시작일은 종료일보다 이전이어야 합니다.")
        else:
            with st.spinner("백테스트를 실행 중입니다..."):
                trades_df, bt_summary, equity_df = cached_backtest(
                    ticker=ticker,
                    start_date_str=bt_start.isoformat(),
                    end_date_str=bt_end.isoformat(),
                    min_signal_rise_pct=float(min_signal_rise_pct),
                    max_upper_wick_ratio=float(max_upper_wick_ratio),
                    min_turnover=float(min_turnover),
                    entry_delay_days=int(entry_delay_days),
                    max_holding_days=int(max_holding_days),
                    stop_loss_pct=float(stop_loss_pct),
                    take_profit_pct=float(take_profit_pct),
                    fee_rate_pct=float(fee_rate_pct),
                )

            if trades_df.empty:
                st.info("조건에 맞는 진입 신호가 없어 거래가 생성되지 않았습니다.")
            else:
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("총 거래", f"{bt_summary['total_trades']}건")
                c2.metric("승률", format_pct(bt_summary["win_rate_pct"]))
                c3.metric("누적 수익률", format_pct(bt_summary["cumulative_return_pct"]))
                c4.metric("최대 낙폭", format_pct(bt_summary["max_drawdown_pct"]))

                c5, c6, c7 = st.columns(3)
                c5.metric("평균 거래 수익률", format_pct(bt_summary["avg_net_return_pct"]))
                c6.metric("평균 보유일", f"{bt_summary['avg_holding_days']:.1f}일")
                c7.metric("Profit Factor", f"{bt_summary['profit_factor']:.2f}")

                if not equity_df.empty:
                    st.markdown("### 누적 자본곡선")
                    st.line_chart(equity_df.set_index("date")[["equity"]], use_container_width=True)

                st.markdown("### 거래 상세")
                bt_view = trades_df.rename(
                    columns={
                        "ticker": "종목코드",
                        "signal_date": "신호일",
                        "entry_date": "진입일",
                        "exit_date": "청산일",
                        "entry_price": "진입가",
                        "exit_price": "청산가",
                        "gross_return_pct": "총수익률(%)",
                        "net_return_pct": "순수익률(%)",
                        "pnl_per_share": "주당손익",
                        "holding_days": "보유일",
                        "exit_reason": "청산사유",
                    }
                )
                st.dataframe(bt_view, use_container_width=True, hide_index=True)

elif menu == "6) 자동평가/알림":
    st.subheader("스크리닝 종목 자동평가 + 알림")
    screened_df = st.session_state["screened_df"]
    screen_date_raw = st.session_state["screened_date"]

    if screened_df.empty:
        st.warning("먼저 스크리닝을 실행해주세요.")
    else:
        screen_date = parse_iso_date(screen_date_raw, fallback=date.today())
        top_n = st.slider("자동평가 대상 수(거래대금 상위)", min_value=5, max_value=40, value=20, step=5)

        if st.button("자동평가 실행", use_container_width=True):
            with st.spinner("규칙 점수를 계산 중입니다..."):
                rule_eval_df = evaluate_screened_candidates(screened_df, as_of_date=screen_date, top_n=top_n)
            st.session_state["rule_eval_df"] = rule_eval_df

        rule_eval_df = st.session_state["rule_eval_df"]
        if rule_eval_df.empty:
            st.info("아직 자동평가 결과가 없습니다. '자동평가 실행' 버튼을 눌러주세요.")
        else:
            st.success(f"자동평가 완료: {len(rule_eval_df)}개 종목")
            view_cols = [
                "ticker",
                "name",
                "rule_score",
                "grade",
                "screen_rise_pct",
                "turnover_ratio20",
                "near_52w_high_pct",
                "above_ma20",
                "ma20_above_ma60",
                "turnover_spike",
                "momentum_5d_positive",
                "comment",
            ]
            view = rule_eval_df[view_cols].rename(
                columns={
                    "ticker": "종목코드",
                    "name": "종목명",
                    "rule_score": "자동평가점수",
                    "grade": "등급",
                    "screen_rise_pct": "스크리닝상승률(%)",
                    "turnover_ratio20": "거래대금20일배수",
                    "near_52w_high_pct": "52주고점근접도(%)",
                    "above_ma20": "종가>20일선",
                    "ma20_above_ma60": "20일선>60일선",
                    "turnover_spike": "거래대금스파이크",
                    "momentum_5d_positive": "5일모멘텀+",
                    "comment": "코멘트",
                }
            )
            st.dataframe(view, use_container_width=True, hide_index=True)

        st.markdown("### 텔레그램 알림")
        alert_type = st.radio("알림 내용", ["스크리닝 결과", "자동평가 결과"], horizontal=True)

        if alert_type == "스크리닝 결과":
            alert_message = build_screening_alert_message(screened_df, screen_date)
        else:
            alert_message = build_rule_alert_message(st.session_state["rule_eval_df"], screen_date)

        edited_message = st.text_area("전송 메시지", value=alert_message, height=220)
        token_default = get_secret_or_env("TELEGRAM_BOT_TOKEN")
        chat_id_default = get_secret_or_env("TELEGRAM_CHAT_ID")
        col1, col2 = st.columns(2)
        with col1:
            bot_token = st.text_input("텔레그램 Bot Token", value=token_default, type="password")
        with col2:
            chat_id = st.text_input("텔레그램 Chat ID", value=chat_id_default)

        send_col1, send_col2 = st.columns([1, 1])
        with send_col1:
            if st.button("텔레그램 전송", use_container_width=True):
                ok, detail = send_telegram_message(bot_token=bot_token, chat_id=chat_id, message=edited_message)
                if ok:
                    st.success("알림 전송 완료")
                else:
                    st.error(f"알림 전송 실패: {detail}")
        with send_col2:
            st.download_button(
                "메시지 텍스트 다운로드",
                data=edited_message.encode("utf-8"),
                file_name=f"alert_{screen_date}.txt",
                mime="text/plain",
                use_container_width=True,
            )

else:
    st.subheader("폰/웹 접속 설정")
    local_ip = get_local_ip()
    st.write("이 앱은 Streamlit 기반 웹앱입니다. 개인용 로컬 환경(같은 네트워크)에서 사용할 수 있습니다.")

    st.markdown("### 실행 명령")
    st.code("./launch_app.command  # 더블클릭 실행 파일", language="bash")
    st.code("./run_web.sh", language="bash")
    st.code("python3 -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501", language="bash")

    st.markdown("### 로컬 네트워크 접속 URL")
    st.code(f"http://{local_ip}:8501", language="text")

    st.markdown("### 로컬(같은 Wi-Fi) 사용 순서")
    st.write("1) 노트북/PC에서 앱 실행")
    st.write("2) 폰을 같은 Wi-Fi에 연결")
    st.write("3) 폰 브라우저에서 위 URL 접속")

    st.markdown("### 참고")
    st.write("- 방화벽이 켜져 있으면 8501 포트를 허용해야 접속됩니다.")
    st.write("- 같은 네트워크 내에서만 접속 가능합니다.")
