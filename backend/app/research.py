from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from src.MarketDataProvider import MarketDataProvider, ProviderError


DEFAULT_REPORT_BASE_URL = "https://reportapi.eastmoney.com"


def load_env_file(path: str | Path = "config/.env") -> None:
    env_path = Path(path)
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def should_search(form_data: dict[str, Any], message: str) -> bool:
    text = " ".join(str(value) for value in form_data.values()) + " " + message
    has_named_asset = any(key in form_data for key in ("stock", "symbol", "股票名称/代码"))
    has_stock_code = bool(_extract_stock_code(text))
    return has_named_asset or has_stock_code or any(key in text for key in ("股票", "代码", "行业", "板块", "研报", "公告", "政策"))


def build_query(form_data: dict[str, Any], message: str) -> str:
    stock = form_data.get("stock") or form_data.get("symbol") or form_data.get("股票名称/代码")
    topic = stock or message[:80] or "交易计划背景"
    return f"{topic} 研报 资讯 风险"


def broker_report_search(query: str, limit: int = 5) -> dict[str, Any]:
    provider = _build_provider()
    result = provider.search_reports(query=query, limit=limit)
    if not result.ok:
        return {
            "available": False,
            "reports": [],
            "message": "公开研报检索暂不可用，已跳过背景信息补充。",
            "provider": result.source,
            "fallback": result.fallback,
            "errors": result.errors,
            "metadata": result.metadata,
        }

    reports = result.data[:limit] if isinstance(result.data, list) else []
    return {
        "available": bool(reports),
        "reports": reports,
        "message": f"已检索到 {len(reports)} 条公开研报背景信息。" if reports else "未检索到匹配的公开研报背景信息。",
        "provider": result.source,
        "fallback": result.fallback,
        "errors": result.errors,
        "metadata": result.metadata,
    }


def _build_provider() -> MarketDataProvider:
    provider = MarketDataProvider()
    provider.register_fetcher("eastmoney_report", _fetch_eastmoney_reports)
    return provider


def _fetch_eastmoney_reports(
    query: str,
    brokers: list[str] | None = None,
    report_type: str | None = None,
    limit: int = 5,
) -> list[dict[str, Any]]:
    load_env_file()
    base_url = os.getenv("EASTMONEY_REPORT_BASE_URL", DEFAULT_REPORT_BASE_URL).rstrip("/")
    today = date.today()
    begin = today - timedelta(days=365)
    params = {
        "pageSize": str(max(limit * 4, 20)),
        "beginTime": begin.strftime("%Y-%m-%d"),
        "endTime": today.strftime("%Y-%m-%d"),
        "pageNo": "1",
        "qType": "0",
        "industryCode": "*",
        "industry": "*",
        "rating": "*",
        "ratingChange": "*",
        "orgCode": "",
        "code": _extract_stock_code(query) or "*",
        "rcode": "",
    }
    url = f"{base_url}/report/list?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json,text/plain,*/*",
            "User-Agent": "Mozilla/5.0",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            raw_text = response.read().decode("utf-8")
            raw = _parse_json_or_jsonp(raw_text)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise ProviderError(f"eastmoney report request failed: {exc}") from exc

    if not isinstance(raw, dict):
        raise ProviderError("eastmoney report returned non-object payload")

    items = raw.get("data") if isinstance(raw.get("data"), list) else []
    items = _filter_reports(items, query, brokers or [], report_type)
    reports = []
    for item in items[:limit]:
        reports.append(
            {
                "title": item.get("title", "无标题"),
                "broker": item.get("orgSName") or item.get("orgName", ""),
                "date": str(item.get("publishDate", "")).split(" ")[0],
                "summary": item.get("summary") or item.get("indvInduName") or "",
                "type": item.get("emRatingName") or item.get("rating", ""),
                "stock": item.get("stockName", ""),
                "stock_code": item.get("stockCode", ""),
                "url": _build_report_pdf_url(item),
            }
        )
    return reports


def _parse_json_or_jsonp(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    if text.startswith("{"):
        parsed = json.loads(text)
    else:
        start = text.find("(")
        end = text.rfind(")")
        if start < 0 or end < start:
            raise json.JSONDecodeError("not json or jsonp", text, 0)
        parsed = json.loads(text[start + 1 : end])
    return parsed if isinstance(parsed, dict) else {}


def _extract_stock_code(query: str) -> str:
    for token in query.replace("，", " ").replace(",", " ").split():
        if token.isdigit() and len(token) == 6:
            return token
    return ""


def _filter_reports(
    items: list[Any],
    query: str,
    brokers: list[str] | None = None,
    report_type: str | None = None,
) -> list[dict[str, Any]]:
    normalized_query = query.strip()
    brokers = brokers or []
    if not normalized_query:
        return [item for item in items if isinstance(item, dict)]

    terms = [part for part in normalized_query.replace("，", " ").replace(",", " ").split() if part]
    filtered = []
    for item in items:
        if not isinstance(item, dict):
            continue
        haystack = " ".join(
            str(item.get(key, ""))
            for key in ("title", "stockName", "stockCode", "orgName", "orgSName", "indvInduName")
        )
        broker_ok = not brokers or any(broker in haystack for broker in brokers)
        type_ok = not report_type or report_type in {"all", "*"} or report_type in haystack
        term_ok = not terms or any(term in haystack for term in terms)
        if broker_ok and type_ok and term_ok:
            filtered.append(item)
    return filtered or [item for item in items if isinstance(item, dict)]


def _build_report_pdf_url(item: dict[str, Any]) -> str:
    info_code = str(item.get("infoCode") or "")
    encode_url = str(item.get("encodeUrl") or "")
    if not info_code or not encode_url:
        return ""
    token = encode_url.split("=", 1)[0]
    return f"https://pdf.dfcfw.com/pdf/H3_{info_code}_1.pdf?{token}.pdf"
