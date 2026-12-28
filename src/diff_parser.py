import re
import subprocess
from typing import List, Optional

from .models import DiffHunk, DiffLine, ParsedFileDiff


_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@.*$")


def parse_unified_diff(diff_text: str) -> List[ParsedFileDiff]:
    """Parses unified git diff output into structured file diffs with exact target line numbers."""
    files: List[ParsedFileDiff] = []
    current_file: Optional[ParsedFileDiff] = None
    current_hunk: Optional[DiffHunk] = None
    new_line_no = 0

    for raw_line in diff_text.splitlines():
        if raw_line.startswith("diff --git "):
            if current_file is not None:
                files.append(current_file)
            parts = raw_line.split(" ")
            path = parts[-1][2:] if parts[-1].startswith("b/") else parts[-1]
            current_file = ParsedFileDiff(path=path)
            current_hunk = None
            continue

        if current_file is None:
            continue

        if raw_line.startswith("new file mode "):
            current_file.is_new = True
        elif raw_line.startswith("deleted file mode "):
            current_file.is_deleted = True
        elif raw_line.startswith("+++ "):
            target = raw_line[4:].strip()
            if target != "/dev/null":
                current_file.path = target[2:] if target.startswith("b/") else target
        elif raw_line.startswith("@@ "):
            match = _HUNK_RE.match(raw_line)
            new_line_no = int(match.group(1)) if match else 1
            current_hunk = DiffHunk(header=raw_line)
            current_file.hunks.append(current_hunk)
        elif current_hunk is not None:
            if raw_line.startswith("+") and not raw_line.startswith("+++"):
                current_hunk.lines.append(DiffLine(line_no=new_line_no, content=raw_line[1:], kind="add"))
                new_line_no += 1
            elif raw_line.startswith("-") and not raw_line.startswith("---"):
                current_hunk.lines.append(DiffLine(line_no=new_line_no, content=raw_line[1:], kind="del"))
            elif raw_line.startswith(" "):
                current_hunk.lines.append(DiffLine(line_no=new_line_no, content=raw_line[1:], kind="ctx"))
                new_line_no += 1

    if current_file is not None:
        files.append(current_file)

    return files


def load_git_diff(repo_path: str, commit: Optional[str] = None, staged: bool = False) -> str:
    """Runs git diff or git show against a local repository."""
    if commit:
        cmd = ["git", "-C", repo_path, "show", "--unified=3", "--format=", commit]
    elif staged:
        cmd = ["git", "-C", repo_path, "diff", "--cached", "--unified=3"]
    else:
        cmd = ["git", "-C", repo_path, "diff", "--unified=3"]

    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return proc.stdout
