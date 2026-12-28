# reviewboard-ai

Multi-perspective **PR Review & Risk Gate** powered by parallel specialist agents and an adversarial **Critic / Consolidator**.

Runs with **zero external dependencies** (pure Python stdlib `asyncio`), works on any local Git diff or commit, and includes a drop-in GitHub Actions workflow.

## Architecture

```text
Git Diff / Commit / PR Patch
        │
        ▼
  Unified Diff Parser (file paths, exact line numbers, added lines)
        │
        ├── SecurityAuditor       (injection, secrets, eval/exec, unsafe deserialization)
        ├── CorrectnessReviewer   (bare except, mutable defaults, swallowed errors, I/O)
        ├── PerformanceReviewer   (blocking calls inside async def, heavy loop ops)
        └── TestAdvisor           (missing test coverage + concrete test suggestions)
        │      (executed in parallel via asyncio.gather)
        ▼
  CriticConsolidator (dedupe, adjust confidence, score risk 0–100, gate decision)
        │
        ▼
  Markdown Summary + Line-Anchored JSON Report (APPROVE | COMMENT | REQUEST_CHANGES)
```

## Project Structure

```text
reviewboard-ai/
├── .github/workflows/
│   └── reviewboard.yml      # Drop-in CI PR gate workflow
├── src/
│   ├── models.py            # DiffHunk, ParsedFileDiff, Finding, ReviewReport
│   ├── diff_parser.py       # Unified diff parser + git CLI helpers
│   ├── reviewers.py         # 4 parallel specialist reviewer agents
│   ├── critic.py            # CriticConsolidator (dedupe, risk score, gate)
│   ├── orchestrator.py      # ReviewBoard runner + Markdown formatter
│   ├── cli.py               # CLI (--repo, --commit, --diff-file, --fail-on-block)
│   └── api.py               # Optional FastAPI server (/review, /reviewers, /health)
└── tests/
    └── test_reviewboard.py  # Async unit & integration tests
```

## Quickstart

### Review a local commit or working tree diff
```bash
# Review HEAD commit in any repo
python3 -m src.cli --repo /path/to/repo --commit HEAD

# Review unstaged working-tree changes as JSON
python3 -m src.cli --repo /path/to/repo --format json

# Review a patch file and fail CI on REQUEST_CHANGES
python3 -m src.cli --diff-file pr.patch --fail-on-block
```

### Run the optional FastAPI server
```bash
pip install -r requirements.txt
uvicorn src.api:app --host 127.0.0.1 --port 8040
```

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```
