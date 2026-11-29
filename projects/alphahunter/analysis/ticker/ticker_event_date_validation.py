"""Ticker-analysis earnings/event date validation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from typing import Any


@dataclass
class TickerEventDateValidation:
    event_data_status: str
    next_earnings_date: str | None = None
    recent_earnings_date: str | None = None
    provider_returned_date: str | None = None
    upcoming_event_risk: str = "unknown"
    recent_event_reaction_status: str = "not_checked"
    event_gate_status: str = "warning"
    event_gate_reason: str = "event data unavailable"
    event_gate_blocks_execution: bool = False
    manual_review_required: bool = False
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_ticker_event_date(
    earnings_event: dict[str, Any],
    *,
    generated_at: str | None = None,
    no_hold_through_event: bool = True,
) -> TickerEventDateValidation:
    """Classify provider event dates without treating stale dates as future risk."""

    generated_date = _date_from_any(generated_at) or datetime.now(timezone.utc).date()
    provider_date_text = (
        earnings_event.get("provider_returned_date")
        or earnings_event.get("next_earnings_date")
        or earnings_event.get("report_date")
    )
    provider_date = _date_from_any(provider_date_text)
    report_time = str(earnings_event.get("report_time") or "unknown").lower()
    if provider_date is None:
        return TickerEventDateValidation(
            event_data_status="unavailable",
            next_earnings_date=None,
            recent_earnings_date=earnings_event.get("recent_earnings_date"),
            provider_returned_date=str(provider_date_text) if provider_date_text else None,
            upcoming_event_risk="unknown",
            event_gate_status="warning",
            event_gate_reason="Next earnings date unavailable from provider.",
            event_gate_blocks_execution=False,
            manual_review_required=True,
            warnings=["Next earnings date unavailable; manual event-risk review required."],
        )

    if provider_date < generated_date:
        return TickerEventDateValidation(
            event_data_status="stale_provider_date",
            next_earnings_date=None,
            recent_earnings_date=provider_date.isoformat(),
            provider_returned_date=provider_date.isoformat(),
            upcoming_event_risk="none_from_stale_date",
            recent_event_reaction_status="manual_review_required",
            event_gate_status="warning",
            event_gate_reason=(
                f"Provider returned {provider_date.isoformat()}, which is before generated date "
                f"{generated_date.isoformat()}; classified as recent/last earnings, not next earnings."
            ),
            event_gate_blocks_execution=False,
            manual_review_required=True,
            warnings=[
                "Provider returned a past earnings date as next earnings.",
                "Past earnings date does not create upcoming no-hold-through event risk.",
            ],
        )

    if provider_date == generated_date:
        same_day_pending = report_time in {"premarket", "before market open", "bmo", "afterhours", "after hours", "amc", "unknown"}
        return TickerEventDateValidation(
            event_data_status="same_day_event",
            next_earnings_date=provider_date.isoformat(),
            provider_returned_date=provider_date.isoformat(),
            upcoming_event_risk="same_day_pending" if same_day_pending else "same_day_review",
            event_gate_status="blocked" if no_hold_through_event and same_day_pending else "warning",
            event_gate_reason="Same-day earnings event requires no-hold-through review.",
            event_gate_blocks_execution=bool(no_hold_through_event and same_day_pending),
            manual_review_required=True,
            warnings=["Same-day earnings event requires manual review."],
        )

    return TickerEventDateValidation(
        event_data_status="future_event",
        next_earnings_date=provider_date.isoformat(),
        provider_returned_date=provider_date.isoformat(),
        upcoming_event_risk="future_event",
        event_gate_status="blocked" if no_hold_through_event else "warning",
        event_gate_reason="Future earnings event visible; no-hold-through rule applies before execution.",
        event_gate_blocks_execution=bool(no_hold_through_event),
        manual_review_required=True,
        warnings=["Future earnings event requires no-hold-through review."],
    )


def apply_event_date_validation(
    earnings_event: dict[str, Any],
    *,
    generated_at: str | None = None,
    no_hold_through_event: bool = True,
) -> dict[str, Any]:
    result = validate_ticker_event_date(
        earnings_event,
        generated_at=generated_at,
        no_hold_through_event=no_hold_through_event,
    )
    out = dict(earnings_event or {})
    out.update(result.to_dict())
    out["provider_returned_date"] = result.provider_returned_date
    out["next_earnings_date"] = result.next_earnings_date
    out["recent_earnings_date"] = result.recent_earnings_date or out.get("recent_earnings_date")
    if result.provider_returned_date and result.next_earnings_date is None:
        out["earnings_risk_label"] = (
            f"Provider stale date {result.provider_returned_date} classified as recent/last earnings; "
            "next earnings unavailable."
        )
    elif result.next_earnings_date:
        out["earnings_risk_label"] = result.event_gate_reason
    else:
        out["earnings_risk_label"] = "Next earnings unavailable; manual event-risk review required."
    return out


def _date_from_any(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        pass
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None
