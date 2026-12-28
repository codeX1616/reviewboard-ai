from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


SEVERITY_ORDER = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}
SEVERITY_WEIGHT = {"critical": 35, "high": 20, "medium": 10, "low": 4, "info": 1}


@dataclass
class DiffLine:
    line_no: int
    content: str
    kind: str  # add | del | ctx


@dataclass
class DiffHunk:
    header: str
    lines: List[DiffLine] = field(default_factory=list)


@dataclass
class ParsedFileDiff:
    path: str
    is_new: bool = False
    is_deleted: bool = False
    hunks: List[DiffHunk] = field(default_factory=list)

    def added_lines(self) -> List[DiffLine]:
        result: List[DiffLine] = []
        for hunk in self.hunks:
            for line in hunk.lines:
                if line.kind == "add":
                    result.append(line)
        return result


@dataclass
class Finding:
    reviewer: str
    rule_id: str
    severity: str  # critical | high | medium | low | info
    file: str
    line: int
    title: str
    detail: str
    suggestion: str
    confidence: float = 0.85

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ReviewReport:
    decision: str  # APPROVE | COMMENT | REQUEST_CHANGES
    risk_score: int
    files_reviewed: List[str]
    findings: List[Finding]
    suggested_tests: List[str]
    reviewer_stats: Dict[str, int]
    deduplicated_count: int
    suppressed_count: int
    duration_ms: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "decision": self.decision,
            "risk_score": self.risk_score,
            "files_reviewed": self.files_reviewed,
            "findings": [f.to_dict() for f in self.findings],
            "suggested_tests": self.suggested_tests,
            "reviewer_stats": self.reviewer_stats,
            "deduplicated_count": self.deduplicated_count,
            "suppressed_count": self.suppressed_count,
            "duration_ms": self.duration_ms,
        }
