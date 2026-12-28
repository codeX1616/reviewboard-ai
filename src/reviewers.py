import re
from typing import List, Tuple

from .models import Finding, ParsedFileDiff


class BaseReviewer:
    name: str = "base"

    async def review(self, files: List[ParsedFileDiff]) -> Tuple[List[Finding], List[str]]:
        raise NotImplementedError


def _is_test_file(path: str) -> bool:
    lower = path.lower()
    return (
        lower.startswith("tests/")
        or "/tests/" in lower
        or lower.endswith("_test.py")
        or "/test_" in lower
        or lower.startswith("test_")
    )


def _is_code_file(path: str) -> bool:
    return path.endswith((".py", ".js", ".ts", ".jsx", ".tsx", ".go", ".sh"))


class SecurityAuditor(BaseReviewer):
    name = "SecurityAuditor"

    _RULES = [
        (
            "SEC001",
            "critical",
            re.compile(r"\b(eval|exec)\s*\("),
            "Dynamic code execution",
            "Avoid eval()/exec() on untrusted input; use ast.literal_eval() or explicit dispatch.",
            0.95,
        ),
        (
            "SEC002",
            "high",
            re.compile(r"subprocess\.\w+\([^)]*shell\s*=\s*True"),
            "Subprocess invoked with shell=True",
            "Pass an argument list with shell=False to prevent command injection.",
            0.95,
        ),
        (
            "SEC003",
            "critical",
            re.compile(r"\bpickle\.loads?\s*\("),
            "Unsafe pickle deserialization",
            "Use JSON or a safe schema-validated format instead of unpickling untrusted bytes.",
            0.92,
        ),
        (
            "SEC004",
            "high",
            re.compile(r"\byaml\.load\s*\((?!.*SafeLoader)"),
            "Unsafe YAML loader",
            "Use yaml.safe_load() instead of yaml.load().",
            0.9,
        ),
        (
            "SEC005",
            "critical",
            re.compile(r"""(?:api[_-]?key|secret|password|token)\s*[:=]\s*["'][A-Za-z0-9_\-/+=]{12,}["']""", re.IGNORECASE),
            "Possible hardcoded secret or credential",
            "Move credentials to environment variables or a secret manager.",
            0.85,
        ),
        (
            "SEC006",
            "high",
            re.compile(r"""(?:execute|executemany)\s*\(\s*f["'].*(?:SELECT|INSERT|UPDATE|DELETE)""", re.IGNORECASE),
            "Possible SQL injection via f-string",
            "Use parameterized queries (? or %s placeholders) instead of string interpolation.",
            0.93,
        ),
        (
            "SEC007",
            "medium",
            re.compile(r"""os\.system\s*\("""),
            "Shell command via os.system()",
            "Replace os.system() with subprocess.run([...], shell=False, check=True).",
            0.88,
        ),
    ]

    async def review(self, files: List[ParsedFileDiff]) -> Tuple[List[Finding], List[str]]:
        findings: List[Finding] = []
        for fdiff in files:
            if fdiff.is_deleted or not _is_code_file(fdiff.path):
                continue
            for line in fdiff.added_lines():
                for rule_id, severity, pattern, title, suggestion, conf in self._RULES:
                    if pattern.search(line.content):
                        findings.append(
                            Finding(
                                reviewer=self.name,
                                rule_id=rule_id,
                                severity=severity,
                                file=fdiff.path,
                                line=line.line_no,
                                title=title,
                                detail=f"Matched pattern on added line: `{line.content.strip()[:100]}`",
                                suggestion=suggestion,
                                confidence=conf if not _is_test_file(fdiff.path) else conf * 0.55,
                            )
                        )
        return findings, []


class CorrectnessReviewer(BaseReviewer):
    name = "CorrectnessReviewer"

    _BARE_EXCEPT_RE = re.compile(r"^\s*except\s*:\s*$")
    _MUTABLE_DEFAULT_RE = re.compile(r"^\s*(?:async\s+)?def\s+\w+\([^)]*=\s*(\[\]|\{\}|set\(\))")
    _SQLITE_CONNECT_RE = re.compile(r"sqlite3\.connect\(")
    _TODO_RE = re.compile(r"\b(TODO|FIXME|HACK|XXX)\b")

    async def review(self, files: List[ParsedFileDiff]) -> Tuple[List[Finding], List[str]]:
        findings: List[Finding] = []
        for fdiff in files:
            if fdiff.is_deleted or not fdiff.path.endswith(".py"):
                continue
            for line in fdiff.added_lines():
                txt = line.content
                if self._BARE_EXCEPT_RE.match(txt):
                    findings.append(
                        Finding(
                            reviewer=self.name,
                            rule_id="COR001",
                            severity="medium",
                            file=fdiff.path,
                            line=line.line_no,
                            title="Bare except clause catches SystemExit/KeyboardInterrupt",
                            detail="Catching everything indiscriminately hides bugs and breaks cancellation.",
                            suggestion="Catch specific exception types or `except Exception as exc:` and handle/log it.",
                            confidence=0.92,
                        )
                    )
                if self._MUTABLE_DEFAULT_RE.search(txt):
                    findings.append(
                        Finding(
                            reviewer=self.name,
                            rule_id="COR002",
                            severity="high",
                            file=fdiff.path,
                            line=line.line_no,
                            title="Mutable default argument in function definition",
                            detail=f"Shared mutable default across calls: `{txt.strip()[:100]}`",
                            suggestion="Default to `None` and initialize a new list/dict/set inside the function body.",
                            confidence=0.94,
                        )
                    )
                if self._SQLITE_CONNECT_RE.search(txt) and "check_same_thread" not in txt:
                    findings.append(
                        Finding(
                            reviewer=self.name,
                            rule_id="COR003",
                            severity="low",
                            file=fdiff.path,
                            line=line.line_no,
                            title="sqlite3.connect() without explicit thread/timeout config",
                            detail="Default connections may raise ProgrammingError or lock errors under concurrency.",
                            suggestion="Consider `check_same_thread=False`, WAL mode, and a `busy_timeout` for concurrent access.",
                            confidence=0.72,
                        )
                    )
                if self._TODO_RE.search(txt):
                    findings.append(
                        Finding(
                            reviewer=self.name,
                            rule_id="COR004",
                            severity="info",
                            file=fdiff.path,
                            line=line.line_no,
                            title="Unresolved TODO/FIXME marker in diff",
                            detail=txt.strip()[:100],
                            suggestion="Track in an issue or resolve before merging.",
                            confidence=0.65,
                        )
                    )
        return findings, []


class PerformanceReviewer(BaseReviewer):
    name = "PerformanceReviewer"

    _ASYNC_DEF_RE = re.compile(r"^\s*async\s+def\s+")
    _SYNC_DEF_RE = re.compile(r"^\s*def\s+")
    _BLOCKING_CALL_RE = re.compile(r"\b(time\.sleep|subprocess\.run|requests\.(?:get|post|put|delete))\s*\(")

    async def review(self, files: List[ParsedFileDiff]) -> Tuple[List[Finding], List[str]]:
        findings: List[Finding] = []
        for fdiff in files:
            if fdiff.is_deleted or not fdiff.path.endswith(".py") or _is_test_file(fdiff.path):
                continue
            in_async = False
            async_indent = 0
            for hunk in fdiff.hunks:
                for line in hunk.lines:
                    if line.kind == "del":
                        continue
                    stripped = line.content.lstrip()
                    indent = len(line.content) - len(stripped)
                    if self._ASYNC_DEF_RE.match(line.content):
                        in_async = True
                        async_indent = indent
                    elif self._SYNC_DEF_RE.match(line.content) and indent <= async_indent:
                        in_async = False
                    elif in_async and indent <= async_indent and stripped:
                        in_async = False

                    if line.kind == "add" and in_async:
                        match = self._BLOCKING_CALL_RE.search(line.content)
                        if match:
                            findings.append(
                                Finding(
                                    reviewer=self.name,
                                    rule_id="PERF001",
                                    severity="high",
                                    file=fdiff.path,
                                    line=line.line_no,
                                    title=f"Blocking call `{match.group(1)}` inside async function",
                                    detail="This blocks the event loop and stalls all concurrent coroutines/tasks.",
                                    suggestion="Use `await asyncio.sleep()`, `asyncio.create_subprocess_exec()`, `httpx.AsyncClient`, or `asyncio.to_thread()`.",
                                    confidence=0.91,
                                )
                            )
        return findings, []


class TestAdvisor(BaseReviewer):
    name = "TestAdvisor"

    _FUNC_DEF_RE = re.compile(r"^\s*(?:async\s+)?def\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\(")

    async def review(self, files: List[ParsedFileDiff]) -> Tuple[List[Finding], List[str]]:
        findings: List[Finding] = []
        suggestions: List[str] = []

        src_files = [f for f in files if not f.is_deleted and _is_code_file(f.path) and not _is_test_file(f.path)]
        test_files = [f for f in files if not f.is_deleted and _is_test_file(f.path)]

        if src_files and not test_files:
            findings.append(
                Finding(
                    reviewer=self.name,
                    rule_id="TST001",
                    severity="medium",
                    file=src_files[0].path,
                    line=1,
                    title="Source files modified without test updates",
                    detail=f"{len(src_files)} code file(s) changed with 0 test files touched in this diff.",
                    suggestion="Add unit or regression tests covering new branches and error paths.",
                    confidence=0.82,
                )
            )

        for fdiff in src_files:
            for line in fdiff.added_lines():
                match = self._FUNC_DEF_RE.match(line.content)
                if match:
                    fn_name = match.group(1)
                    if not fn_name.startswith("_"):
                        suggestions.append(
                            f"Test `{fn_name}` in `{fdiff.path}`: happy path, empty/invalid input, and failure handling."
                        )

        return findings, suggestions[:8]
