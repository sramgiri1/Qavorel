"""Deterministic industry tailwind component for Alpha Score v1."""

from __future__ import annotations

from scoring_types import ComponentScore, ScoreInputBundle, ScoringContext

from components._helpers import component_result, confidence_from_missing


def _search_text(bundle: ScoreInputBundle, rules: dict) -> str:
    fields = rules.get("source_fields", ["sector", "industry", "company_name"])
    return " ".join(str(bundle.universe_record.get(field, "")) for field in fields).lower()


def calculate(bundle: ScoreInputBundle, context: ScoringContext) -> ComponentScore:
    rules = context.industry_tailwind_rules
    text = _search_text(bundle, rules)
    best = {
        "category": "none_or_unknown",
        "match_strength": "none_or_unknown",
        "matched_keywords": [],
        "score": rules["scores"]["none_or_unknown"],
    }
    for category, category_rules in rules["categories"].items():
        for strength in ["strong", "moderate", "indirect"]:
            key = f"{strength}_keywords"
            matches = [keyword for keyword in category_rules.get(key, []) if keyword.lower() in text]
            if not matches:
                continue
            candidate_score = rules["scores"][strength]
            if candidate_score > best["score"]:
                best = {
                    "category": category,
                    "match_strength": strength,
                    "matched_keywords": matches,
                    "score": candidate_score,
                }
    if best["score"] == 0:
        generic_matches = [keyword for keyword in rules.get("generic_keywords", []) if keyword.lower() in text]
        if generic_matches:
            best = {
                "category": "generic_exposure",
                "match_strength": "generic",
                "matched_keywords": generic_matches,
                "score": rules["scores"]["generic"],
            }

    missing = []
    if not bundle.universe_record.get("sector") and not bundle.universe_record.get("industry"):
        missing.append("sector_or_industry")

    explanation = (
        f"Industry tailwind matched category {best['category']} with strength "
        f"{best['match_strength']} using deterministic keyword rules."
    )
    return component_result(
        bundle=bundle,
        context=context,
        component_name="industry_tailwind",
        raw_score=float(best["score"]),
        input_signals=[],
        explanation=explanation,
        missing_inputs=missing,
        confidence=confidence_from_missing(missing),
        contributions=[
            {
                "signal_name": "universe.sector_industry",
                "points": float(best["score"]),
                "max_points": 10,
                "reason": f"matched_category={best['category']}; matched_keywords={best['matched_keywords']}",
            }
        ],
    )

