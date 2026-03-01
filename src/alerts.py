from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd
import requests


def build_screening_alert_message(
    screened_df: pd.DataFrame,
    screen_date: date | str,
    *,
    max_items: int = 10,
) -> str:
    if screened_df.empty:
        return f"[단기투자 스크리닝] {screen_date}\n조건 충족 종목이 없습니다."

    lines = [f"[단기투자 스크리닝] {screen_date}", f"총 {len(screened_df)}개 종목 충족"]
    for row in screened_df.head(max_items).itertuples():
        rise_pct = float(getattr(row, "rise_pct", 0.0))
        turnover = float(getattr(row, "turnover", 0.0))
        lines.append(f"- {row.ticker} {row.name} | {rise_pct:.2f}% | 거래대금 {turnover/100_000_000:.0f}억")
    return "\n".join(lines)


def build_rule_alert_message(
    rule_df: pd.DataFrame,
    screen_date: date | str,
    *,
    max_items: int = 10,
) -> str:
    if rule_df.empty:
        return f"[자동평가] {screen_date}\n평가 결과가 없습니다."

    lines = [f"[자동평가] {screen_date}", f"평가 대상 {len(rule_df)}개"]
    for row in rule_df.head(max_items).itertuples():
        lines.append(f"- {row.ticker} {row.name} | 점수 {int(row.rule_score)} | 등급 {row.grade}")
    return "\n".join(lines)


def send_telegram_message(bot_token: str, chat_id: str, message: str) -> tuple[bool, str]:
    if not bot_token or not chat_id:
        return False, "Bot Token 또는 Chat ID가 비어 있습니다."

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    try:
        response = requests.post(
            url,
            data={"chat_id": chat_id, "text": message},
            timeout=10,
        )
        response.raise_for_status()
    except Exception as exc:
        return False, str(exc)

    payload: dict[str, Any] = response.json()
    if not payload.get("ok"):
        return False, str(payload)
    return True, "전송 성공"

