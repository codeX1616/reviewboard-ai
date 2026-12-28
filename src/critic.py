from typing import Dict, List, Tuple

from .models import Finding, SEVERITY_ORDER, SEVERITY_WEIGHT


class CriticConsolidator:
    """
    Adversarial consolidation stage:
      - Deduplicates overlapping findings on (file, line, rule_id)
      - Suppresses low-confidence noise (e.g., fixture patterns in tests)
      - Computes a bounded risk score (0-100) and final PR gate decision
    """

    def __init__(self, min_confidence: float = 0.6):
        self.min_confidence = min_confidence

    def consolidate(
        self,
        raw_findings: List[Finding],
    ) -> Tuple[List[Finding], int, int, int, str]:
        best_by_key: Dict[Tuple[str, int, str], Finding] = {}
        deduped = 0
        suppressed = 0

        for item in raw_findings:
            if item.confidence < self.min_confidence:
                suppressed += 1
                continue
            key = (item.file, item.line, item.rule_id)
            existing = best_by_key.get(key)
            if existing is None:
                best_by_key[key] = item
            else:
                deduped += 1
                if (SEVERITY_ORDER[item.severity], item.confidence) > (
                    SEVERITY_ORDER[existing.severity],
                    existing.confidence,
                ):
                    best_by_key[key] = item

        ordered = sorted(
            best_by_key.values(),
            key=lambda f: (-SEVERITY_ORDER[f.severity], f.file, f.line, f.rule_id),
        )

        risk_score = min(100, sum(SEVERITY_WEIGHT.get(f.severity, 1) for f in ordered))
        has_critical = any(f.severity == "critical" for f in ordered)
        has_high = any(f.severity == "high" for f in ordered)

        if has_critical or risk_score >= 45:
            decision = "REQUEST_CHANGES"
        elif has_high or ordered:
            decision = "COMMENT"
        else:
            decision = "APPROVE"

        return ordered, deduped, suppressed, risk_score, decision
