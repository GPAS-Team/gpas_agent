import json
import re
import unittest
from pathlib import Path

from evidence import read_response, select_response
from replay import render, replay

ROOT = Path(__file__).resolve().parents[1]


class ReplayTest(unittest.TestCase):
    def setUp(self):
        self.case = json.loads((ROOT / "examples/review.json").read_text(encoding="utf-8"))

    def test_one_foreground_batch_and_one_correction(self):
        result = replay(self.case)
        self.assertEqual(result["status"], "PASS")
        calls = result["calls"]
        self.assertEqual(
            [c["agent"] for c in calls], ["planner", "researcher", "reflector", "reflector"]
        )
        self.assertTrue(all(c["async"] is False for c in calls))
        self.assertIn("A/passages/0", calls[2]["blockers"][0])
        self.assertEqual(calls[1]["ids"], ["A", "B"])
        self.assertEqual([c["verdict"] for c in calls[2:]], ["REVISE", "PASS"])
        self.assertEqual([p["id"] for p in result["pending"]], ["C", "D"])
        self.assertNotIn("99", render(result))
        self.assertEqual(render(result).count("独立文献篇数 90"), 2)

    def test_single_assignment_without_revision(self):
        self.case["plan"]["tasks"][1]["status"] = "需授权"
        self.case["initial_table"].pop()
        self.case["initial_table"][0]["values"]["独立文献篇数"] = 90
        self.case["answer"] = "甲索引去重后有 90 篇文献。"
        self.case["limitations"] = "乙索引待授权，暂不能比较。"
        result = replay(self.case)
        self.assertEqual(len(result["calls"]), 3)
        self.assertEqual(result["calls"][1]["ids"], ["A"])
        self.assertEqual(result["status"], "PASS")

    def test_no_authorized_assignment(self):
        for task in self.case["plan"]["tasks"]:
            task["status"] = "需授权"
        result = replay(self.case)
        self.assertEqual(result["status"], "PENDING")
        self.assertEqual(len(result["calls"]), 1)
        self.assertNotIn("draft", result)

    def test_invalid_plan_fails_closed(self):
        self.case["plan"]["tasks"][0]["status"] = "未确定"
        with self.assertRaises(ValueError):
            replay(self.case)

    def test_one_correction_limit(self):
        self.case["limitations"] = ""
        result = replay(self.case)
        self.assertEqual(result["status"], "REVISE")
        self.assertEqual(len(result["calls"]), 4)
        self.assertNotIn("draft", result)
        with self.assertRaises(ValueError):
            render(result)

    def test_reject_unverified_evidence(self):
        source = self.case["sources"]["A"]
        with self.assertRaises(ValueError):
            read_response(source, "B")
        for command in ["knowledge graph", "knowledge search"]:
            with self.assertRaises(ValueError):
                read_response({**source, "command": command}, "A")
        source["response"]["title"] = "改写后的题名"
        with self.assertRaises(ValueError):
            replay(self.case)

    def test_pointer_resolution(self):
        response = {"a/b": [{"~x": 9}]}
        self.assertEqual(select_response(response, "/a~1b/0/~0x"), 9)
        self.assertIs(select_response(response, ""), response)
        for pointer in ("x", "/a~2", "/a~1b/01", "/a~1b/-1", "/a~1b/2", "/absent"):
            with self.assertRaises(ValueError):
                select_response(response, pointer)


class BundleTest(unittest.TestCase):
    def test_role_contract(self):
        for role in ("planner", "researcher", "reflector"):
            path = ROOT / f"AGENT-BUNDLE/agents/agents/{role}.md"
            header = path.read_text(encoding="utf-8").split("---")[1]
            self.assertIn(f"name: {role}\n", header)
            self.assertIn("async: false\n", header)
            self.assertIn("systemPromptMode: replace\n", header)
            if role == "reflector":
                self.assertNotIn("bash", header)

    def test_markdown_links(self):
        for path in [ROOT / "README.md", *(ROOT / "AGENT-BUNDLE").rglob("*.md")]:
            for link in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
                self.assertTrue((path.parent / link).is_file(), f"{path.name} → {link}")


if __name__ == "__main__":
    unittest.main()
