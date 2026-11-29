"""Data fetching for the AlphaHunter nightly scanner MVP.

M3 routes data through the lightweight provider fallback layer. The scanner
still receives the same StockData shape that M1 used.
"""

from __future__ import annotations

from datetime import datetime, timezone

from .providers.provider_errors import ProviderError
from .providers.provider_router import ProviderRouter
from .types import StockData


class DataFetchError(RuntimeError):
    """Raised when a ticker cannot be fetched."""


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class ProviderRouterDataFetcher:
    def __init__(
        self,
        provider_config_path: str | None = None,
        *,
        forced_provider: str | None = None,
        no_cache: bool = False,
        refresh_cache: bool = False,
        provider_mode: str | None = None,
        request_timeout_seconds: int | None = None,
        max_fmp_calls: int | None = None,
        progress: bool = False,
        verbose_provider: bool = False,
        heartbeat_path: str | None = None,
        total_tickers: int | None = None,
    ) -> None:
        self.router = ProviderRouter(
            provider_config_path,
            forced_provider=forced_provider,
            no_cache=no_cache,
            refresh_cache=refresh_cache,
            provider_mode=provider_mode,
            request_timeout_seconds=request_timeout_seconds,
            max_fmp_calls=max_fmp_calls,
            progress=progress,
            verbose_provider=verbose_provider,
            heartbeat_path=heartbeat_path,
            total_tickers=total_tickers,
        )

    def fetch(self, ticker: str, period: str = "1y") -> StockData:
        try:
            ticker_data = self.router.fetch_ticker(ticker, period)
            return StockData(
                ticker=ticker,
                company_name=ticker_data.company_name or ticker,
                info={
                    "market_cap": ticker_data.market_cap,
                    "sector": ticker_data.sector,
                    "industry": ticker_data.industry,
                    "description": ticker_data.description,
                    "exchange": ticker_data.exchange,
                    "country": ticker_data.country,
                    "currency": ticker_data.currency,
                    "latest_price_time": ticker_data.latest_price_time,
                    "revenue": ticker_data.revenue,
                    "revenue_ttm": ticker_data.revenue_ttm,
                    "revenue_growth": ticker_data.revenue_growth,
                    "earnings_growth": ticker_data.earnings_growth,
                    "gross_margin": ticker_data.gross_margin,
                    "operating_margin": ticker_data.operating_margin,
                    "free_cash_flow": ticker_data.free_cash_flow,
                    "free_cash_flow_ttm": ticker_data.free_cash_flow_ttm,
                    "debt_to_equity": ticker_data.debt_to_equity,
                    "profit_margin": ticker_data.profit_margin,
                    "return_on_equity": ticker_data.return_on_equity,
                    "earnings_date": ticker_data.earnings_date,
                    "upcoming_earnings_date": ticker_data.upcoming_earnings_date,
                    "last_earnings_date": ticker_data.last_earnings_date,
                    "recent_news": ticker_data.recent_news,
                    "analyst_events": ticker_data.analyst_events,
                    "shares_outstanding": ticker_data.shares_outstanding,
                    "total_debt": ticker_data.total_debt,
                    "total_cash": ticker_data.total_cash,
                    "shareholders_equity": ticker_data.shareholders_equity,
                    "provider_sources": ticker_data.provider_sources,
                    "field_sources": ticker_data.field_sources,
                    "formulas_used": ticker_data.formulas_used,
                    "data_quality": ticker_data.data_quality,
                    "provider_warnings": ticker_data.warnings,
                    "provider_errors": ticker_data.errors,
                    "provider_missing_fields": ticker_data.missing_fields,
                    "provider_conflicts": ticker_data.provider_conflicts,
                    "provider_quality_score": ticker_data.data_quality_score,
                    "provider_quality_band": ticker_data.data_quality_band,
                    "provider_confidence_adjustment": ticker_data.confidence_adjustment,
                    "primary_provider": ticker_data.primary_provider,
                    "raw_info_available": True,
                },
                price_history=ticker_data.price_history,
                fetched_at=utc_now(),
                warnings=ticker_data.warnings,
            )
        except ProviderError as exc:
            raise DataFetchError(str(exc)) from exc
        except Exception as exc:
            raise DataFetchError(f"{type(exc).__name__}: {exc}") from exc

    def write_provider_logs(self, output_dir: str):
        return self.router.write_provider_logs(output_dir)


# Backward-compatible name for M1 imports. The implementation now uses the
# provider router and still falls back to yfinance when no API keys are present.
YFinanceDataFetcher = ProviderRouterDataFetcher
