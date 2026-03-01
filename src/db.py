from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd


DEFAULT_DB_PATH = Path("data/trading_journal.db")


def init_db(db_path: Path = DEFAULT_DB_PATH) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT NOT NULL,
                name TEXT NOT NULL,
                entry_date TEXT NOT NULL,
                exit_date TEXT,
                entry_price REAL NOT NULL,
                exit_price REAL,
                quantity REAL NOT NULL,
                reason TEXT NOT NULL,
                memo TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()


def insert_trade(payload: dict[str, Any], db_path: Path = DEFAULT_DB_PATH) -> int:
    with sqlite3.connect(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO trades (
                ticker, name, entry_date, exit_date, entry_price, exit_price, quantity, reason, memo
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload["ticker"],
                payload["name"],
                payload["entry_date"],
                payload.get("exit_date"),
                payload["entry_price"],
                payload.get("exit_price"),
                payload["quantity"],
                payload["reason"],
                payload.get("memo"),
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)


def delete_trade(trade_id: int, db_path: Path = DEFAULT_DB_PATH) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute("DELETE FROM trades WHERE id = ?", (trade_id,))
        conn.commit()


def load_trades(db_path: Path = DEFAULT_DB_PATH) -> pd.DataFrame:
    with sqlite3.connect(db_path) as conn:
        return pd.read_sql_query("SELECT * FROM trades ORDER BY entry_date DESC, id DESC", conn)


def replace_trades(df: pd.DataFrame, db_path: Path = DEFAULT_DB_PATH) -> int:
    if df.empty:
        return 0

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
    missing = [col for col in required_cols if col not in df.columns]
    if missing:
        raise ValueError(f"필수 컬럼 누락: {', '.join(missing)}")

    payload = df[required_cols].copy()

    with sqlite3.connect(db_path) as conn:
        conn.execute("DELETE FROM trades")
        payload.to_sql("trades", conn, if_exists="append", index=False)
        conn.commit()
        cur = conn.execute("SELECT COUNT(*) FROM trades")
        row = cur.fetchone()
        return int(row[0] if row else 0)
