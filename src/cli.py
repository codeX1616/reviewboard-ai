import argparse
import asyncio
import json
import sys

from .diff_parser import load_git_diff
from .orchestrator import ReviewBoard, format_markdown


def main():
    parser = argparse.ArgumentParser(description="Multi-perspective PR review & risk gate")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--diff-file", help="Path to unified diff file")
    group.add_argument("--repo", help="Path to local git repository")
    parser.add_argument("--commit", help="Commit/ref to inspect when using --repo (e.g., HEAD)")
    parser.add_argument("--staged", action="store_true", help="Review staged diff when using --repo")
    parser.add_argument("--format", choices=["markdown", "json"], default="markdown")
    parser.add_argument("--fail-on-block", action="store_true", help="Exit non-zero on REQUEST_CHANGES")
    args = parser.parse_args()

    if args.diff_file:
        with open(args.diff_file, "r", encoding="utf-8") as f:
            diff_text = f.read()
    elif args.repo:
        diff_text = load_git_diff(args.repo, commit=args.commit, staged=args.staged)
    else:
        diff_text = sys.stdin.read()

    board = ReviewBoard()
    report = asyncio.run(board.review_diff(diff_text))

    if args.format == "json":
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(format_markdown(report))

    if args.fail_on_block and report.decision == "REQUEST_CHANGES":
        sys.exit(2)


if __name__ == "__main__":
    main()
