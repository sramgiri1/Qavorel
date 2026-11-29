"""Shared global email sections."""

from __future__ import annotations

import html
from typing import Any

from .email_labels import human_label
from .email_types import EmailSection


def source_confidence_section(payload: dict[str, Any]) -> EmailSection:
    rows = []
    for group, values in payload.items():
        if isinstance(values, dict):
            detail = "; ".join(f"{_label(k)}: {human_label(v, fallback='Unavailable')}" for k, v in values.items())
        else:
            detail = human_label(values)
        rows.append(f"<tr><th>{html.escape(_label(group))}</th><td>{html.escape(detail)}</td></tr>")
    if not rows:
        rows.append("<tr><th>Broker actions</th><td>None.</td></tr>")
    text = "\n".join(f"- {_label(k)}: {v}" for k, v in payload.items()) or "- Broker actions: none."
    return EmailSection("Source Confidence", f"<table>{''.join(rows)}</table>", text=text, section_id="source_confidence")


def safety_status_section(payload: dict[str, Any]) -> EmailSection:
    rows = "".join(f"<tr><th>{html.escape(_label(k))}</th><td>{html.escape(human_label(v, fallback='Unavailable'))}</td></tr>" for k, v in payload.items())
    text = "\n".join(f"- {_label(k)}: {human_label(v, fallback='Unavailable')}" for k, v in payload.items())
    return EmailSection("Safety Status", f"<table>{rows}</table>", text=text, section_id="safety_status")


def report_status_section(payload: dict[str, Any]) -> EmailSection:
    rows = "".join(f"<tr><th>{html.escape(_label(k))}</th><td>{html.escape(human_label(v, fallback='Unavailable'))}</td></tr>" for k, v in payload.items())
    text = "\n".join(f"- {_label(k)}: {human_label(v, fallback='Unavailable')}" for k, v in payload.items())
    return EmailSection("Report Status", f"<table>{rows}</table>", text=text, section_id="report_status")


def _label(value: Any) -> str:
    return str(value).replace("_", " ").strip().title()
