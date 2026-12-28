import unittest

from src.critic import CriticConsolidator
from src.diff_parser import parse_unified_diff
from src.models import Finding
from src.orchestrator import ReviewBoard, format_markdown


SAMPLE_RISKY_DIFF = """diff --git a/app/service.py b/app/service.py
index 1111111..2222222 100644
--- a/app/service.py
+++ b/app/service.py
@@ -1,2 +1,14 @@
+import subprocess, time
+async def handle_request(items=[]):
+    time.sleep(1)
+    try:
+        eval("1 + 1")
+        subprocess.run("ls", shell=True)
+    except:
+        pass
"""

SAMPLE_CLEAN_DIFF = """diff --git a/app/math_util.py b/app/math_util.py
index 1111111..2222222 100644
--- a/app/math_util.py
+++ b/app/math_util.py
@@ -1,1 +1,3 @@
+def add(a: int, b: int) -> int:
+    return a + b
diff --git a/tests/test_math_util.py b/tests/test_math_util.py
index 1111111..2222222 100644
--- a/tests/test_math_util.py
+++ b/tests/test_math_util.py
@@ -1,1 +1,3 @@
+def test_add():
+    assert True
"""


class TestReviewBoard(unittest.IsolatedAsyncioTestCase):
    def test_parse_unified_diff_line_numbers(self):
        files = parse_unified_diff(SAMPLE_RISKY_DIFF)
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].path, "app/service.py")
        added = files[0].added_lines()
        self.assertEqual(added[0].line_no, 1)
        self.assertIn("eval(", added[4].content)

    async def test_risky_diff_requests_changes(self):
        board = ReviewBoard()
        report = await board.review_diff(SAMPLE_RISKY_DIFF)
        self.assertEqual(report.decision, "REQUEST_CHANGES")
        rules = {f.rule_id for f in report.findings}
        self.assertTrue({"SEC001", "SEC002", "COR001", "COR002", "PERF001", "TST001"}.issubset(rules))
        self.assertGreaterEqual(report.risk_score, 45)
        self.assertIn("REQUEST_CHANGES", format_markdown(report))

    async def test_clean_diff_approves(self):
        board = ReviewBoard()
        report = await board.review_diff(SAMPLE_CLEAN_DIFF)
        self.assertEqual(report.decision, "APPROVE")
        self.assertEqual(report.risk_score, 0)
        self.assertTrue(len(report.suggested_tests) >= 1)

    def test_critic_dedup_and_suppress(self):
        critic = CriticConsolidator(min_confidence=0.6)
        f1 = Finding("A", "SEC001", "critical", "x.py", 10, "t", "d", "s", confidence=0.8)
        f2 = Finding("B", "SEC001", "critical", "x.py", 10, "t", "d", "s", confidence=0.95)
        f_noise = Finding("A", "SEC001", "medium", "tests/x.py", 3, "t", "d", "s", confidence=0.4)
        out, deduped, suppressed, score, decision = critic.consolidate([f1, f2, f_noise])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].confidence, 0.95)
        self.assertEqual(deduped, 1)
        self.assertEqual(suppressed, 1)
        self.assertEqual(decision, "REQUEST_CHANGES")


if __name__ == "__main__":
    unittest.main()
