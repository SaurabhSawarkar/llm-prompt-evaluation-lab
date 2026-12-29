import unittest
import lab


class ExtractionTests(unittest.TestCase):
    def test_missing_is_not_null(self):
        expected = lab.golden_lookup["p02"]
        self.assertEqual(lab.score_accuracy(expected, expected), 3)
        for value in (dict(company="Harbor Kite", role="Android Engineer"),
                      dict(expected, years_experience_required=0)):
            self.assertEqual(lab.score_accuracy(value, expected), 2)

    def test_data_split(self):
        self.assertEqual(set(lab.golden_lookup), set(lab.snippet_lookup))
        for row in lab.snippets:
            self.assertEqual(set(row), {"id", "snippet"})
            self.assertEqual(set(lab.golden_lookup[row["id"]]),
                             {"id", "company", "role", "years_experience_required"})

    def test_parser(self):
        self.assertEqual(lab.parse('Output: {"role":"QA"}'), {"role":"QA"})
        self.assertIsNone(lab.parse("unknown"))

    def test_all_prompts(self):
        self.assertEqual(len(lab.STRATEGIES), 4)
        for build in lab.STRATEGIES.values():
            for row in lab.snippets:
                self.assertEqual(build(row["snippet"])[-1]["content"], row["snippet"])
