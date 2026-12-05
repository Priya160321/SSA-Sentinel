"""
Risk scoring engine (spec sections 25-27).

Design principle: never emit a bare number. Every RiskAssessment carries
the per-category contribution, the weight, and the evidence that produced
it, so the frontend "Investigation" view can show exactly how the score
was built (spec section 26).

Anti-double-counting (spec 27): each AnomalyType maps to exactly one risk
category. A satellite can have many POSITION_VARIANCE events across
several source pairs, but that category's contribution is capped at its
configured weight regardless of how many events feed it -- so five
correlated position-variance anomalies from the same underlying event
cannot each add their own full weight.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from app.anomaly.types import AnomalyEvent, AnomalyType, AnomalySeverity
from app.core.thresholds import Thresholds, DEFAULT_THRESHOLDS


class RiskClassification(str, Enum):
    SAFE = "SAFE"
    CAUTION = "CAUTION"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


# Map each anomaly type to the risk category (weight key) it contributes to.
_CATEGORY_FOR_TYPE: dict[AnomalyType, str] = {
    AnomalyType.INVALID_TLE: "validation",
    AnomalyType.CHECKSUM_FAILURE: "validation",
    AnomalyType.STALE_EPOCH: "freshness",
    AnomalyType.FUTURE_EPOCH: "freshness",
    AnomalyType.MISSING_UPDATE: "missing_update",
    AnomalyType.POSITION_VARIANCE: "position_variance",
    AnomalyType.VELOCITY_SHIFT: "velocity_shift",
    AnomalyType.ORBITAL_DRIFT: "orbital_drift",
    AnomalyType.SOURCE_FAILURE: "source_health",
    AnomalyType.SOURCE_INCOMPLETE: "source_health",
}

# Within a category, a CRITICAL-severity event contributes the category's
# full weight; a WARNING-severity event contributes half. This is the
# documented, transparent scoring formula (spec 27).
_SEVERITY_FRACTION = {
    AnomalySeverity.CRITICAL: 1.0,
    AnomalySeverity.WARNING: 0.5,
    AnomalySeverity.INFO: 0.15,
}


@dataclass
class RiskContribution:
    category: str
    weight: float
    contribution: float
    triggering_events: list[str]  # human-readable messages, for the explain view

    def to_dict(self) -> dict:
        return {
            "category": self.category,
            "weight": self.weight,
            "contribution": round(self.contribution, 2),
            "triggering_events": self.triggering_events,
        }


@dataclass
class RiskAssessment:
    score: float
    classification: RiskClassification
    contributions: list[RiskContribution]

    def to_dict(self) -> dict:
        return {
            "score": round(self.score, 2),
            "classification": self.classification.value,
            "contributions": [c.to_dict() for c in self.contributions],
        }


def _classify(score: float, thresholds: Thresholds) -> RiskClassification:
    if score <= thresholds.risk_safe_max:
        return RiskClassification.SAFE
    if score <= thresholds.risk_caution_max:
        return RiskClassification.CAUTION
    if score <= thresholds.risk_warning_max:
        return RiskClassification.WARNING
    return RiskClassification.CRITICAL


def calculate_risk(
    events: list[AnomalyEvent],
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
) -> RiskAssessment:
    """
    Weighted, explainable, bounded [0,100] risk score. Per category, the
    contribution is weight * max(severity_fraction across that category's
    events) -- i.e. the worst single event in a category determines that
    category's contribution, so repeated correlated events in one category
    don't stack past that category's own weight (anti-double-counting).
    """
    weights = thresholds.risk_weights
    by_category: dict[str, list[AnomalyEvent]] = {cat: [] for cat in weights}

    for event in events:
        category = _CATEGORY_FOR_TYPE.get(event.type)
        if category is None or category not in weights:
            continue
        by_category[category].append(event)

    contributions: list[RiskContribution] = []
    total = 0.0
    for category, weight in weights.items():
        cat_events = by_category[category]
        if not cat_events:
            continue
        best_fraction = max(_SEVERITY_FRACTION[e.severity] for e in cat_events)
        contribution = weight * best_fraction
        total += contribution
        contributions.append(RiskContribution(
            category=category,
            weight=weight,
            contribution=contribution,
            triggering_events=[e.message for e in cat_events],
        ))

    bounded_score = max(0.0, min(100.0, total))
    classification = _classify(bounded_score, thresholds)

    return RiskAssessment(score=bounded_score, classification=classification, contributions=contributions)
