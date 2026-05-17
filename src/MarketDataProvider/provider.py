"""Provider orchestration for market data.

This module intentionally starts as a thin orchestration layer. Concrete
fetchers can be filled in behind the same public methods without changing the
training, review, or research engines.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .registry import active_http_sources
from .types import Capability, DataResult, Market, ProviderError


Fetcher = Callable[..., Any]


class MarketDataProvider:
    """Unified market data facade with explicit fallback reporting."""

    def __init__(self) -> None:
        self._fetchers: dict[str, Fetcher] = {}

    def register_fetcher(self, source_id: str, fetcher: Fetcher) -> None:
        """Register a concrete fetcher for a source id from the registry."""

        self._fetchers[source_id] = fetcher

    def search_reports(
        self,
        query: str,
        brokers: list[str] | None = None,
        report_type: str | None = None,
        limit: int = 5,
    ) -> DataResult:
        return self._run_chain(
            "research",
            "A",
            query=query,
            brokers=brokers or [],
            report_type=report_type,
            limit=limit,
        )

    def get_quote(self, symbol: str, market: Market = "A") -> DataResult:
        return self._run_chain("quote", market, symbol=symbol, market=market)

    def get_kline(
        self,
        symbol: str,
        market: Market = "A",
        period: str = "daily",
        start: str | None = None,
        end: str | None = None,
    ) -> DataResult:
        return self._run_chain(
            "kline",
            market,
            symbol=symbol,
            market=market,
            period=period,
            start=start,
            end=end,
        )

    def get_announcements(self, symbol: str, market: Market = "A", limit: int = 10) -> DataResult:
        return self._run_chain("announcements", market, symbol=symbol, market=market, limit=limit)

    def get_news(self, query: str, market: Market = "A", limit: int = 10) -> DataResult:
        return self._run_chain("news", market, query=query, market=market, limit=limit)

    def get_company_profile(self, symbol: str, market: Market = "A") -> DataResult:
        return self._run_chain("company_profile", market, symbol=symbol, market=market)

    def _run_chain(self, capability: Capability, target_market: Market, **kwargs: Any) -> DataResult:
        errors: list[str] = []
        attempted = []

        for source in active_http_sources(capability, target_market):
            attempted.append(source.id)
            fetcher = self._fetchers.get(source.id)
            if fetcher is None:
                errors.append(f"{source.id}: no fetcher registered")
                continue

            try:
                data = fetcher(**kwargs)
            except ProviderError as exc:
                errors.append(f"{source.id}: {exc}")
                continue
            except Exception as exc:  # Keep provider failures from breaking training flows.
                errors.append(f"{source.id}: {type(exc).__name__}: {exc}")
                continue

            if data in (None, "", [], {}):
                errors.append(f"{source.id}: empty result")
                continue

            return DataResult(
                ok=True,
                data=data,
                source=source.id,
                fallback=len(errors) > 0,
                errors=errors,
                metadata={"attempted": attempted},
            )

        return DataResult(
            ok=False,
            data=None,
            source="",
            fallback=True,
            errors=errors,
            metadata={"attempted": attempted, "capability": capability, "market": target_market},
        )
