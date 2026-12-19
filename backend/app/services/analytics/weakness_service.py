"""Recurring Weakness & Mistake Pattern Detection Service (Phase 14)."""

from collections import defaultdict
import re
from typing import Literal

from backend.app.core.config import Settings
from backend.app.schemas.analytics import MistakePatternItem, TrendDirection
from backend.app.services.analytics.performance_service import ReliableEvalSample

_STOPWORDS = {
    "the", "a", "an", "and", "or", "to", "of", "in", "on", "for", "with",
    "is", "are", "was", "were", "be", "not", "did", "does", "candidate",
    "answer", "missing", "concept", "concepts", "explain", "explained",
    "about", "properly", "clearly", "mention", "mentioned", "using", "use",
}


def _normalize_pattern_key(text: str) -> tuple[str, str]:
    clean = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    tokens = [t for t in clean.split() if t not in _STOPWORDS and len(t) > 2]
    if not tokens:
        fallback = " ".join(text.strip().lower().split()[:4])
        return fallback or "general_gap", text.strip()
    key = "_".join(tokens[:4])
    return key, text.strip()


def detect_mistake_patterns(
    samples: list[ReliableEvalSample],
    settings: Settings,
) -> list[MistakePatternItem]:
    """Identify recurring mistakes & missing concepts across questions/sessions with trend."""
    if not samples:
        return []

    ordered = sorted(samples, key=lambda s: s.evaluation.created_at)
    mid = max(1, len(ordered) // 2)

    buckets: dict[str, dict] = defaultdict(
        lambda: {
            "label": "",
            "kind": "mistake",
            "occurrences": 0,
            "first_half": 0,
            "second_half": 0,
            "sessions": set(),
            "categories": set(),
            "question_ids": [],
            "evaluation_ids": [],
            "evidence": [],
        }
    )

    for idx, sample in enumerate(ordered):
        fb = sample.evaluation.feedback or {}
        half_key = "first_half" if idx < mid else "second_half"

        entries: list[tuple[Literal["mistake", "missing_concept", "coding_gap", "behavioral_gap"], str]] = []
        for m in fb.get("incorrect_statements") or []:
            entries.append(("mistake", str(m)))
        for mc in fb.get("missing_concepts") or []:
            entries.append(("missing_concept", str(mc)))

        cd = fb.get("coding_details") or {}
        if isinstance(cd, dict):
            edge = str(cd.get("edge_case_handling") or "").lower()
            if any(w in edge for w in ["miss", "fail", "partial", "incomplete", "incorrect", "not handled"]):
                entries.append(("coding_gap", f"Edge-case handling: {cd.get('edge_case_handling')}"))

        star = fb.get("behavioral_star") or {}
        if isinstance(star, dict):
            for el in star.get("missing_elements") or []:
                entries.append(("behavioral_gap", f"Missing STAR {el}"))

        seen_in_sample: set[str] = set()
        for kind, raw_text in entries:
            if not raw_text.strip():
                continue
            pkey, label = _normalize_pattern_key(raw_text)
            if pkey in seen_in_sample:
                continue
            seen_in_sample.add(pkey)

            b = buckets[pkey]
            if not b["label"]:
                b["label"] = label
                b["kind"] = kind
            b["occurrences"] += 1
            b[half_key] += 1
            b["sessions"].add(sample.session.id)
            b["categories"].add(sample.category)
            if sample.evaluation.question_id not in b["question_ids"]:
                b["question_ids"].append(sample.evaluation.question_id)
            if sample.evaluation.id not in b["evaluation_ids"]:
                b["evaluation_ids"].append(sample.evaluation.id)
            if len(b["evidence"]) < 4 and raw_text.strip() not in b["evidence"]:
                b["evidence"].append(raw_text.strip())

    min_occ = settings.analytics_min_mistake_occurrences
    patterns: list[MistakePatternItem] = []
    for pkey, b in buckets.items():
        # Distinguish one-time mistakes from recurring weaknesses
        if b["occurrences"] < min_occ:
            continue

        if len(ordered) < 4:
            trend: TrendDirection = "insufficient_data"
        elif b["second_half"] < b["first_half"]:
            trend = "improving"
        elif b["second_half"] > b["first_half"]:
            trend = "worsening"
        else:
            trend = "stable"

        severity: Literal["high", "medium", "low"] = (
            "high" if b["occurrences"] >= 4 or len(b["sessions"]) >= 3 else
            ("medium" if b["occurrences"] >= 2 else "low")
        )
        patterns.append(
            MistakePatternItem(
                pattern_key=pkey,
                pattern_label=b["label"],
                pattern_kind=b["kind"],
                occurrences=b["occurrences"],
                session_count=len(b["sessions"]),
                trend=trend,
                severity=severity,
                related_categories=sorted(b["categories"]),
                supporting_question_ids=b["question_ids"][:10],
                supporting_evaluation_ids=b["evaluation_ids"][:10],
                sample_evidence=b["evidence"],
            )
        )

    patterns.sort(key=lambda x: (x.occurrences, x.session_count), reverse=True)
    return patterns
