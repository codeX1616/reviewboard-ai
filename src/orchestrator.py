import asyncio
import time
from typing import Dict, List

from .critic import CriticConsolidator
from .diff_parser import parse_unified_diff
from .models import Finding, ReviewReport
from .reviewers import BaseReviewer, CorrectnessReviewer, PerformanceReviewer, SecurityAuditor, TestAdvisor


class ReviewBoard:
    """Runs all specialist reviewers concurrently and consolidates via CriticConsolidator."""

    def __init__(self, reviewers: List[BaseReviewer] | None = None, min_confidence: float = 0.6):
        self.reviewers = reviewers or [
            SecurityAuditor(),
            CorrectnessReviewer(),
            PerformanceReviewer(),
            TestAdvisor(),
        ]
        self.critic = CriticConsolidator(min_confidence=min_confidence)

    async def review_diff(self, diff_text: str) -> ReviewReport:
        t0 = time.monotonic()
        files = parse_unified_diff(diff_text)

        raw_results = await asyncio.gather(*(r.review(files) for r in self.reviewers))

        raw_findings: List[Finding] = []
        suggested_tests: List[str] = []
        reviewer_stats: Dict[str, int] = {}

        for reviewer, (findings, test_ideas) in zip(self.reviewers, raw_results):
            reviewer_stats[reviewer.name] = len(findings)
            raw_findings.extend(findings)
            suggested_tests.extend(test_ideas)

        consolidated, deduped, suppressed, risk_score, decision = self.critic.consolidate(raw_findings)
        duration_ms = int((time.monotonic() - t0) * 1000)

        return ReviewReport(
            decision=decision,
            risk_score=risk_score,
            files_reviewed=[f.path for f in files if not f.is_deleted],
            findings=consolidated,
            suggested_tests=suggested_tests,
            reviewer_stats=reviewer_stats,
            deduplicated_count=deduped,
            suppressed_count=suppressed,
            duration_ms=duration_ms,
        )


def format_markdown(report: ReviewReport) -> str:
    lines = [
        f"## ReviewBoard AI Verdict: **{report.decision}**",
        "",
        f"- **Risk Score:** `{report.risk_score}/100`",
        f"- **Files Reviewed:** {len(report.files_reviewed)}",
        f"- **Findings:** {len(report.findings)} (deduped: {report.deduplicated_count}, suppressed: {report.suppressed_count})",
        f"- **Duration:** {report.duration_ms} ms",
        "",
    ]

    if report.findings:
        lines.append("### Findings")
        lines.append("")
        for f in report.findings:
            lines.append(
                f"- **[{f.severity.upper()}] {f.rule_id}** `{f.file}:{f.line}` — *{f.title}* ({f.reviewer}, conf={f.confidence:.2f})"
            )
            lines.append(f"  - {f.detail}")
            lines.append(f"  - **Fix:** {f.suggestion}")
        lines.append("")
    else:
        lines.append("No issues found across all specialist reviewers.")
        lines.append("")

    if report.suggested_tests:
        lines.append("### Suggested Tests")
        lines.append("")
        for idea in report.suggested_tests:
            lines.append(f"- {idea}")
        lines.append("")

    return "\n".join(lines)
