from __future__ import annotations

from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup


NAVER_FINANCE_BASE = "https://finance.naver.com"
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    )
}


def _get_soup(url: str, timeout: int = 10) -> BeautifulSoup:
    response = requests.get(url, headers=DEFAULT_HEADERS, timeout=timeout)
    response.raise_for_status()
    return BeautifulSoup(response.text, "html.parser")


def fetch_stock_news(ticker: str, limit: int = 10) -> list[dict[str, Any]]:
    url = (
        f"{NAVER_FINANCE_BASE}/item/news_news.naver"
        f"?code={ticker}&page=1&sm=title_entity_id.basic&clusterId="
    )
    soup = _get_soup(url)
    rows = soup.select("table.type5 tr")
    items: list[dict[str, Any]] = []

    for row in rows:
        title_td = row.select_one("td.title")
        if title_td is None:
            continue
        anchor = title_td.select_one("a")
        if anchor is None:
            continue

        title = anchor.get_text(strip=True)
        link = urljoin(NAVER_FINANCE_BASE, anchor.get("href", ""))
        info = row.select_one("td.info")
        date_td = row.select_one("td.date")

        items.append(
            {
                "title": title,
                "source": info.get_text(strip=True) if info else "",
                "published_at": date_td.get_text(strip=True) if date_td else "",
                "url": link,
            }
        )
        if len(items) >= limit:
            break

    return items


def fetch_broker_reports(ticker: str, limit: int = 10) -> list[dict[str, Any]]:
    url = (
        f"{NAVER_FINANCE_BASE}/research/company_list.naver"
        f"?searchType=itemCode&itemCode={ticker}&page=1"
    )
    soup = _get_soup(url)
    rows = soup.select("table.type_1 tr")
    items: list[dict[str, Any]] = []

    for row in rows:
        title_td = row.select_one("td.tit")
        if title_td is None:
            continue
        anchor = title_td.select_one("a")
        if anchor is None:
            continue

        tds = row.select("td")
        if len(tds) < 5:
            continue

        items.append(
            {
                "title": anchor.get_text(strip=True),
                "broker": tds[1].get_text(strip=True),
                "researcher": tds[2].get_text(strip=True),
                "published_at": tds[4].get_text(strip=True),
                "url": urljoin(NAVER_FINANCE_BASE, anchor.get("href", "")),
            }
        )
        if len(items) >= limit:
            break

    return items

