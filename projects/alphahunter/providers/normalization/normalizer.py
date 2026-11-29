"""Normalize provider-specific records into Phase 1 schemas."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from normalization.data_quality_builder import build_data_quality
from normalization.schema_validator import validate_records
from normalization.source_reference_builder import build_source_reference, utc_now
from provider_types import ProviderCapability, ProviderRequest, ProviderResult, ProviderStatus

SINGLE_CAPABILITY_SCHEMAS = {
    ProviderCapability.COMPANY_PROFILE: "company.schema.json",
    ProviderCapability.SECURITY: "security.schema.json",
}

LIST_CAPABILITY_SCHEMAS = {
    ProviderCapability.PRICE_HISTORY: "daily_price.schema.json",
    ProviderCapability.QUARTERLY_FUNDAMENTALS: "quarterly_fundamentals.schema.json",
    ProviderCapability.ANNUAL_FUNDAMENTALS: "annual_fundamentals.schema.json",
    ProviderCapability.EARNINGS_EVENTS: "earnings_event.schema.json",
    ProviderCapability.EARNINGS_TRANSCRIPTS: "earnings_transcript.schema.json",
    ProviderCapability.NEWS: "news_event.schema.json",
    ProviderCapability.ANALYST_EVENTS: "analyst_event.schema.json",
    ProviderCapability.INSTITUTIONAL_HOLDINGS: "institutional_holding.schema.json",
    ProviderCapability.INSIDER_TRANSACTIONS: "insider_transaction.schema.json",
}


class AlphaHunterNormalizer:
    def __init__(self, provider_name: str = "mock") -> None:
        self.provider_name = provider_name

    def no_data_result(self, capability: ProviderCapability, symbol: str) -> ProviderResult:
        fetched_at = utc_now()
        data = None if capability in SINGLE_CAPABILITY_SCHEMAS else []
        return ProviderResult(
            success=False,
            status=ProviderStatus.NO_DATA,
            provider_name=self.provider_name,
            data=data,
            errors=[f"No {capability.value} fixture found for symbol {symbol}."],
            warnings=[],
            fetched_at=fetched_at,
            source_reference=None,
            confidence=0.0,
            data_quality=build_data_quality(
                quality_status="unknown",
                completeness_score=0.0,
                freshness_score=0.0,
                consistency_score=0.0,
                warnings=["Ticker was not found in local mock fixtures."],
                missing_fields=[capability.value],
                last_validated_at=fetched_at,
            ),
            raw_record_count=0,
            normalized_record_count=0,
            request=ProviderRequest(capability=capability, symbol=symbol),
        )

    def result_for(
        self,
        *,
        capability: ProviderCapability,
        symbol: str,
        raw_payload: Any,
        normalized_data: Any,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> ProviderResult:
        schema_name = SINGLE_CAPABILITY_SCHEMAS.get(capability) or LIST_CAPABILITY_SCHEMAS[capability]
        records = normalized_data if isinstance(normalized_data, list) else [normalized_data]
        errors = validate_records(records, schema_name)
        fetched_at = utc_now()
        source_reference = records[0].get("source_reference") if records else None
        data_quality = records[0].get("data_quality") if records else None
        raw_count = len(raw_payload) if isinstance(raw_payload, list) else int(raw_payload is not None)
        normalized_count = len(records)
        return ProviderResult(
            success=not errors,
            status=ProviderStatus.SUCCESS if not errors else ProviderStatus.VALIDATION_ERROR,
            provider_name=self.provider_name,
            data=normalized_data if not errors else ([] if isinstance(normalized_data, list) else None),
            errors=errors,
            warnings=[] if not errors else ["Normalized provider output failed Phase 1 schema validation."],
            fetched_at=fetched_at,
            source_reference=source_reference,
            confidence=records[0].get("confidence", 0.0) if records else 0.0,
            data_quality=data_quality,
            raw_record_count=raw_count,
            normalized_record_count=0 if errors else normalized_count,
            request=ProviderRequest(
                capability=capability,
                symbol=symbol,
                start_date=start_date,
                end_date=end_date,
            ),
        )

    def normalize_company_profile(self, raw: dict[str, Any]) -> dict[str, Any]:
        fetched_at = raw.get("fetched_at") or utc_now()
        source = self._source(raw, "manual_upload", fetched_at)
        return self._with_common(
            raw,
            {
                "id": f"company_{raw['symbol']}",
                "ticker": raw["symbol"],
                "company_name": raw["companyName"],
                "legal_name": raw.get("legalName", raw["companyName"]),
                "cik": raw["cik"],
                "lei": raw.get("lei"),
                "country": raw["country"],
                "exchange": raw["exchange"],
                "sector": raw["sector"],
                "industry": raw["industry"],
                "description": raw["description"],
                "website": raw["website"],
                "employees": raw.get("employees"),
                "fiscal_year_end": raw.get("fiscalYearEnd"),
                "active": raw.get("active", True),
            },
            source,
            fetched_at,
        )

    def normalize_security(self, raw: dict[str, Any]) -> dict[str, Any]:
        fetched_at = raw.get("fetched_at") or utc_now()
        source = self._source(raw, "exchange_data", fetched_at)
        as_of_date = raw.get("asOfDate")
        return self._with_common(
            raw,
            {
                "id": f"security_{raw['symbol']}_common",
                "company_id": f"company_{raw['symbol']}",
                "ticker": raw["symbol"],
                "exchange": raw["exchange"],
                "security_type": raw["securityType"],
                "currency": raw["currency"],
                "primary_listing": raw.get("primaryListing", True),
                "isin": raw.get("isin"),
                "cusip": raw.get("cusip"),
                "figi": raw.get("figi"),
                "share_class": raw.get("shareClass"),
                "active": raw.get("active", True),
                "market_cap": self._as_of_metric(as_of_date, raw["currency"], raw["marketCap"], "USD", source),
                "shares_outstanding": self._as_of_metric(as_of_date, raw["currency"], raw["sharesOutstanding"], "shares", source),
                "free_float": self._as_of_metric(as_of_date, raw["currency"], raw["freeFloat"], "shares", source),
            },
            source,
            fetched_at,
        )

    def normalize_daily_price(self, raw: dict[str, Any]) -> dict[str, Any]:
        fetched_at = raw.get("fetched_at") or utc_now()
        source = self._source(raw, "exchange_data", fetched_at)
        currency = raw.get("currency", "USD")
        date = raw["date"]
        return self._with_common(
            raw,
            {
                "id": f"daily_price_{raw['symbol']}_{date.replace('-', '_')}",
                "security_id": f"security_{raw['symbol']}_common",
                "ticker": raw["symbol"],
                "date": date,
                "open": self._market_metric(date, currency, raw["open"], "USD", source),
                "high": self._market_metric(date, currency, raw["high"], "USD", source),
                "low": self._market_metric(date, currency, raw["low"], "USD", source),
                "close": self._market_metric(date, currency, raw["close"], "USD", source),
                "adjusted_close": self._market_metric(date, currency, raw["adjustedClose"], "USD", source),
                "volume": self._market_metric(date, currency, raw["volume"], "shares", source),
                "dollar_volume": self._market_metric(date, currency, raw["dollarVolume"], "USD", source),
                "split_adjusted": raw.get("splitAdjusted", True),
                "dividend_adjusted": raw.get("dividendAdjusted", True),
            },
            source,
            fetched_at,
        )

    def normalize_quarterly_fundamentals(self, raw: dict[str, Any]) -> dict[str, Any]:
        fetched_at = raw.get("fetched_at") or utc_now()
        source = self._source(raw, "sec_filing", fetched_at)
        base = self._period_base(raw)
        fields = {
            name: self._financial_metric(raw, name, source, quarterly=True)
            for name in [
                "revenue",
                "gross_profit",
                "operating_income",
                "net_income",
                "eps_basic",
                "eps_diluted",
                "free_cash_flow",
                "operating_cash_flow",
                "capital_expenditures",
                "gross_margin",
                "operating_margin",
                "net_margin",
                "cash_and_equivalents",
                "total_debt",
                "shareholders_equity",
                "shares_outstanding_basic",
                "shares_outstanding_diluted",
            ]
        }
        return self._with_common(raw, {**base, **fields, "restated": raw.get("restated", False)}, source, fetched_at)

    def normalize_annual_fundamentals(self, raw: dict[str, Any]) -> dict[str, Any]:
        fetched_at = raw.get("fetched_at") or utc_now()
        source = self._source(raw, "sec_filing", fetched_at)
        base = self._period_base(raw, quarterly=False)
        fields = {
            name: self._financial_metric(raw, name, source, quarterly=False)
            for name in [
                "revenue",
                "gross_profit",
                "operating_income",
                "net_income",
                "eps_basic",
                "eps_diluted",
                "free_cash_flow",
                "operating_cash_flow",
                "capital_expenditures",
                "gross_margin",
                "operating_margin",
                "net_margin",
                "cash_and_equivalents",
                "total_debt",
                "shareholders_equity",
            ]
        }
        return self._with_common(raw, {**base, **fields}, source, fetched_at)

    def normalize_earnings_event(self, raw: dict[str, Any]) -> dict[str, Any]:
        fetched_at = raw.get("fetched_at") or utc_now()
        source = self._source(raw, "press_release", fetched_at)
        payload = {
            **self._event_base(raw),
            "event_date": raw["eventDate"],
            "event_time": raw.get("eventTime"),
            "revenue_actual": self._event_metric(raw, "revenue_actual", source),
            "revenue_estimate": self._event_metric(raw, "revenue_estimate", source),
            "eps_actual": self._event_metric(raw, "eps_actual", source),
            "eps_estimate": self._event_metric(raw, "eps_estimate", source),
            "revenue_surprise_percentage": self._event_metric(raw, "revenue_surprise_percentage", source, "ratio"),
            "eps_surprise_percentage": self._event_metric(raw, "eps_surprise_percentage", source, "ratio"),
            "guidance_status": raw.get("guidanceStatus", "unknown"),
            "transcript_available": raw.get("transcriptAvailable", False),
            "press_release_url": raw.get("pressReleaseUrl"),
        }
        return self._with_common(raw, payload, source, fetched_at)

    def normalize_earnings_transcript(self, raw: dict[str, Any]) -> dict[str, Any]:
        fetched_at = raw.get("fetched_at") or utc_now()
        source = self._source(raw, "earnings_transcript", fetched_at)
        sections = []
        for section in raw["transcriptSections"]:
            sections.append(
                {
                    "section_id": section["sectionId"],
                    "section_type": section["sectionType"],
                    "start_paragraph_index": section["startParagraphIndex"],
                    "end_paragraph_index": section["endParagraphIndex"],
                    "start_line_index": section["startLineIndex"],
                    "end_line_index": section["endLineIndex"],
                    "text": section["text"],
                    "source_reference": source,
                }
            )
        citations = [
            self._transcript_citation(item, source) for item in raw.get("preparedRemarks", [])
        ]
        q_and_a = [
            self._transcript_citation(item, source) for item in raw.get("questionAndAnswer", [])
        ]
        payload = {
            **self._event_base(raw),
            "event_date": raw["eventDate"],
            "transcript_text": raw["transcriptText"],
            "transcript_sections": sections,
            "speakers": raw["speakers"],
            "prepared_remarks": citations,
            "question_and_answer": q_and_a,
        }
        return self._with_common(raw, payload, source, fetched_at)

    def normalize_news_event(self, raw: dict[str, Any]) -> dict[str, Any]:
        fetched_at = raw.get("fetched_at") or utc_now()
        source = self._source(raw, "news_article", fetched_at)
        sentiment = raw.get("sentiment")
        payload = {
            "id": f"news_event_{raw['symbol']}_{raw['publishedAt'][:10].replace('-', '_')}_{raw.get('eventType', 'other')}",
            "company_id": f"company_{raw['symbol']}",
            "ticker": raw["symbol"],
            "published_at": raw["publishedAt"],
            "title": raw["title"],
            "summary": raw["summary"],
            "url": raw["url"],
            "publisher": raw["publisher"],
            "author": raw.get("author"),
            "event_type": raw.get("eventType", "other"),
            "sentiment": None
            if sentiment is None
            else {
                "label": sentiment["label"],
                "score": sentiment["score"],
                "source_reference": source,
            },
            "related_symbols": raw.get("relatedSymbols", [raw["symbol"]]),
        }
        return self._with_common(raw, payload, source, fetched_at)

    def normalize_analyst_event(self, raw: dict[str, Any]) -> dict[str, Any]:
        fetched_at = raw.get("fetched_at") or utc_now()
        source = self._source(raw, "analyst_report", fetched_at)
        currency = raw.get("currency", "USD")
        payload = {
            "id": f"analyst_event_{raw['symbol']}_{raw['eventDate'].replace('-', '_')}",
            "company_id": f"company_{raw['symbol']}",
            "ticker": raw["symbol"],
            "event_date": raw["eventDate"],
            "firm": raw["firm"],
            "analyst_name": raw.get("analystName"),
            "action_type": raw.get("actionType", "unknown"),
            "previous_rating": raw.get("previousRating", "unknown"),
            "new_rating": raw.get("newRating", "unknown"),
            "previous_price_target": self._as_of_metric(raw["eventDate"], currency, raw["previousPriceTarget"], "USD", source),
            "new_price_target": self._as_of_metric(raw["eventDate"], currency, raw["newPriceTarget"], "USD", source),
            "currency": currency,
        }
        return self._with_common(raw, payload, source, fetched_at)

    def normalize_institutional_holding(self, raw: dict[str, Any]) -> dict[str, Any]:
        fetched_at = raw.get("fetched_at") or utc_now()
        source = self._source(raw, "sec_filing", fetched_at)
        currency = raw.get("currency", "USD")
        date = raw["reportDate"]
        payload = {
            "id": f"institutional_holding_{raw['symbol']}_{raw['institutionId']}_{date.replace('-', '_')}",
            "company_id": f"company_{raw['symbol']}",
            "ticker": raw["symbol"],
            "institution_name": raw["institutionName"],
            "institution_id": raw.get("institutionId"),
            "report_date": date,
            "filing_date": raw["filingDate"],
            "shares_held": self._as_of_metric(date, currency, raw["sharesHeld"], "shares", source),
            "market_value": self._as_of_metric(date, currency, raw["marketValue"], "USD", source),
            "percentage_of_shares_outstanding": self._as_of_metric(date, currency, raw["percentageOfSharesOutstanding"], "ratio", source),
            "change_in_shares": self._as_of_metric(date, currency, raw["changeInShares"], "shares", source),
            "change_percentage": self._as_of_metric(date, currency, raw["changePercentage"], "ratio", source),
            "source_form": raw.get("sourceForm"),
        }
        return self._with_common(raw, payload, source, fetched_at)

    def normalize_insider_transaction(self, raw: dict[str, Any]) -> dict[str, Any]:
        fetched_at = raw.get("fetched_at") or utc_now()
        source = self._source(raw, "sec_filing", fetched_at)
        currency = raw.get("currency", "USD")
        date = raw["transactionDate"]
        payload = {
            "id": f"insider_transaction_{raw['symbol']}_{date.replace('-', '_')}",
            "company_id": f"company_{raw['symbol']}",
            "ticker": raw["symbol"],
            "insider_name": raw["insiderName"],
            "insider_title": raw["insiderTitle"],
            "transaction_date": date,
            "filing_date": raw["filingDate"],
            "transaction_type": raw.get("transactionType", "unknown"),
            "shares": self._as_of_metric(date, currency, raw["shares"], "shares", source),
            "price": self._as_of_metric(date, currency, raw["price"], "USD", source),
            "total_value": self._as_of_metric(date, currency, raw["totalValue"], "USD", source),
            "ownership_after_transaction": self._as_of_metric(date, currency, raw["ownershipAfterTransaction"], "shares", source),
            "source_form": raw.get("sourceForm"),
        }
        return self._with_common(raw, payload, source, fetched_at)

    def _source(self, raw: dict[str, Any], default_type: str, fetched_at: str) -> dict[str, Any]:
        source = raw.get("source", {})
        return build_source_reference(
            provider_name=self.provider_name,
            source_id=source.get("source_id", f"{self.provider_name}_{raw.get('symbol', 'record')}_{default_type}"),
            source_type=source.get("source_type", default_type),
            retrieved_at=source.get("retrieved_at", fetched_at),
            source_url=source.get("source_url"),
            document_id=source.get("document_id"),
            filing_accession_number=source.get("filing_accession_number"),
            published_at=source.get("published_at"),
            title=source.get("title"),
            author=source.get("author"),
            reliability_score=source.get("reliability_score", raw.get("confidence", 0.9)),
            notes=source.get("notes", ["Mock fixture data for provider contract testing."]),
        )

    def _with_common(
        self,
        raw: dict[str, Any],
        payload: dict[str, Any],
        source: dict[str, Any],
        fetched_at: str,
    ) -> dict[str, Any]:
        record = deepcopy(payload)
        record.setdefault("id", f"{raw.get('recordType', 'record')}_{raw.get('symbol', 'UNKNOWN')}")
        record.update(
            {
                "schema_version": raw.get("schema_version", "1.0.0"),
                "created_at": raw.get("created_at", fetched_at),
                "updated_at": raw.get("updated_at", fetched_at),
                "source_provider": self.provider_name,
                "source_reference": source,
                "fetched_at": fetched_at,
                "confidence": raw.get("confidence", 0.9),
                "data_quality": build_data_quality(
                    quality_status=raw.get("quality_status", "valid"),
                    completeness_score=raw.get("completeness_score", 0.96),
                    freshness_score=raw.get("freshness_score", 0.94),
                    consistency_score=raw.get("consistency_score", 0.95),
                    warnings=raw.get("warnings", []),
                    missing_fields=raw.get("missing_fields", []),
                    last_validated_at=raw.get("last_validated_at", fetched_at),
                ),
                "notes": raw.get("notes", ["Normalized from provider fixture."]),
            }
        )
        return {key: value for key, value in record.items() if value is not None}

    def _period_base(self, raw: dict[str, Any], quarterly: bool = True) -> dict[str, Any]:
        base = {
            "id": raw["id"],
            "company_id": f"company_{raw['symbol']}",
            "ticker": raw["symbol"],
            "fiscal_year": raw["fiscalYear"],
            "period_start": raw["periodStart"],
            "period_end": raw["periodEnd"],
            "report_date": raw.get("reportDate", raw.get("eventDate")),
            "currency": raw.get("currency", "USD"),
        }
        if quarterly:
            base["fiscal_quarter"] = raw["fiscalQuarter"]
        return base

    def _event_base(self, raw: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": raw["id"],
            "company_id": f"company_{raw['symbol']}",
            "ticker": raw["symbol"],
            "fiscal_year": raw["fiscalYear"],
            "fiscal_quarter": raw["fiscalQuarter"],
        }

    def _financial_metric(self, raw: dict[str, Any], field: str, source: dict[str, Any], quarterly: bool) -> dict[str, Any]:
        unit = raw.get("units", {}).get(field, "USD")
        metric = {
            "period_start": raw["periodStart"],
            "period_end": raw["periodEnd"],
            "fiscal_year": raw["fiscalYear"],
            "currency": raw.get("currency", "USD"),
            "reported_value": raw[field],
            "normalized_value": raw[field],
            "unit": unit,
            "source_reference": source,
        }
        if quarterly:
            metric["fiscal_quarter"] = raw["fiscalQuarter"]
        return metric

    def _event_metric(self, raw: dict[str, Any], field: str, source: dict[str, Any], unit: str | None = None) -> dict[str, Any]:
        return {
            "period_start": raw["periodStart"],
            "period_end": raw["periodEnd"],
            "fiscal_year": raw["fiscalYear"],
            "fiscal_quarter": raw["fiscalQuarter"],
            "currency": raw.get("currency", "USD"),
            "reported_value": raw[field],
            "normalized_value": raw[field],
            "unit": unit or raw.get("units", {}).get(field, "USD"),
            "source_reference": source,
        }

    def _as_of_metric(
        self,
        as_of_date: str,
        currency: str,
        value: float | int,
        unit: str,
        source: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "as_of_date": as_of_date,
            "currency": currency,
            "reported_value": value,
            "normalized_value": value,
            "unit": unit,
            "source_reference": source,
        }

    def _market_metric(
        self,
        date: str,
        currency: str,
        value: float | int,
        unit: str,
        source: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "date": date,
            "currency": currency,
            "reported_value": value,
            "normalized_value": value,
            "unit": unit,
            "source_reference": source,
        }

    def _transcript_citation(self, item: dict[str, Any], source: dict[str, Any]) -> dict[str, Any]:
        return {
            "citation_id": item["citationId"],
            "section_id": item["sectionId"],
            "paragraph_index": item["paragraphIndex"],
            "line_start": item["lineStart"],
            "line_end": item["lineEnd"],
            "speaker_id": item.get("speakerId"),
            "text": item["text"],
            "source_reference": source,
        }
