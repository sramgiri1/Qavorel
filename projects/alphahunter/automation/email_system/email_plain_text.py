"""Plain-text renderer for Qavorel email contracts."""

from __future__ import annotations

import re

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_text

from .email_labels import replace_machine_labels
from .email_types import QavorelEmailContract


def render_contract_text(contract: QavorelEmailContract) -> str:
    lines = [
        PRODUCT_BRAND,
        contract.hero_title,
        contract.hero_subtitle,
        f"Generated: {contract.generated_at}",
        "",
    ]
    if contract.summary_metrics:
        lines.append("Executive Summary")
        for item in contract.summary_metrics:
            lines.append(f"- {item.get('label')}: {item.get('value')}")
        lines.append("")
    for section in contract.main_sections:
        lines.append(section.title)
        lines.append("-" * min(60, max(8, len(section.title))))
        text = section.text or _html_to_text(section.html)
        lines.append(text.strip())
        lines.append("")
    lines.append(contract.footer_disclaimer)
    return brand_text(replace_machine_labels("\n".join(line for line in lines if line is not None).strip() + "\n"))


def _html_to_text(value: str) -> str:
    text = re.sub(r"<br\s*/?>", "\n", value or "", flags=re.I)
    text = re.sub(r"</(p|tr|div|section|h[1-6])>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()
