import json
import os
import unittest
from unittest.mock import Mock, patch

import reviewer


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.data = {"parsed_files": [{"path": "sample.py", "functions": [
            {"name": "sample", "code": "def sample(): return 1"}
        ]}]}

    def test_key_required(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": " "}):
            with self.assertRaises(KeyError):
                reviewer.review_code(self.data)

    def test_failure_excluded_and_logs_redacted(self):
        client = Mock()
        client.models.generate_content.side_effect = RuntimeError("sensitive-detail")
        with patch.object(reviewer.time, "sleep"), self.assertLogs(level="WARNING") as logs:
            output = reviewer._review(self.data, client)
        self.assertNotIn("sensitive-detail", str(logs.output) + str(output))
        self.assertEqual(output["skipped"], 1)
        self.assertEqual(output["reviews"], [])
        self.assertEqual(output["total_issues"], 0)

    def test_clean_invalid_and_real_findings_are_separate(self):
        client = Mock()
        self.data["parsed_files"][0]["functions"] *= 3
        client.models.generate_content.side_effect = [
            Mock(text="{}"),
            Mock(text=json.dumps({"comment": "No significant issues found."})),
            Mock(text=json.dumps({"comment": "Missing validation", "category": "bug",
                                  "severity": "high", "confidence": 80})),
        ]
        out = reviewer._review(self.data, client)
        self.assertEqual((out["clean"], out["skipped"], out["total_issues"]), (1, 1, 1))
        self.assertEqual(out["high_severity"], 1)
