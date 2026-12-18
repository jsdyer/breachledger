"""Keep the evidence comparison tied to reviewed sources and tracker filters."""
from copy import deepcopy
from html import escape
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import trends


class AICases(unittest.TestCase):
    def setUp(self):
        self.cases = json.loads((ROOT / "editorial/cases.json").read_text(encoding="utf-8"))
        self.index = json.loads((ROOT / "data/latest.json").read_text(encoding="utf-8"))

    def test_comparison_has_evidence_for_each_labelled_case(self):
        page = trends.render(self.index, None, self.cases)
        self.assertIn('href="#ai"', page)
        self.assertIn('<section id="ai">', page)
        self.assertIn('href="../?ai=any"', page)
        panel = trends.ai_cases(self.cases)
        labels = {"confirmed": "Confirmed by the organization", "reported": "Reported", "suspected": "Suspected"}
        for case in self.cases:
            path = f'href="../cases/{case["id"]}/"'
            if case["ai"] is None:
                self.assertNotIn(path, panel)
                continue
            row = next(item for item in panel.split("</li>") if path in item)
            evidence, = [entry for entry in case["timeline"] if entry.get("aiEvidence")]
            source = next(link for link in case["links"] if link["id"] == evidence["source"])
            self.assertIn(labels[case["ai"]], row)
            self.assertIn(escape(evidence["text"]), row)
            self.assertIn(trends.day(evidence["date"]), row)
            self.assertIn("Reviewed " + trends.day(case["reviewed"]), row)
            self.assertIn(f'href="{escape(source["url"])}"', row)

    def test_no_ai_cases_does_not_leave_a_broken_jump(self):
        page = trends.render(self.index, None, [c for c in self.cases if c["ai"] is None])
        self.assertNotIn('href="#ai"', page)
        self.assertNotIn('href="../?ai=any"', page)

    def test_new_case_escapes_evidence_and_fails_closed_on_invalid_sources(self):
        case = deepcopy(next(c for c in self.cases if c["ai"]))
        case["id"] = "another-case"
        event = next(step for step in case["timeline"] if step.get("aiEvidence"))
        event["text"] = "Review <example>"
        self.assertIn("Review &lt;example&gt;", trends.ai_cases([case]))
        with self.assertRaises(ValueError):
            trends.ai_cases([dict(case, ai=None)])
        with self.assertRaises(ValueError):
            trends.ai_cases([dict(case, timeline=[])])
        with self.assertRaises(ValueError):
            trends.ai_cases([dict(case, timeline=[event, event])])
        with self.assertRaises(ValueError):
            trends.ai_cases([dict(case, links=[])])


if __name__ == "__main__":
    unittest.main()
