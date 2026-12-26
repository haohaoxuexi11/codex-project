import unittest
from research import build_graph, check_citations


class ResearchTests(unittest.TestCase):
    def test_local(self):
        r = build_graph().invoke({"question": "远程办公试点跟踪什么", "web": False, "ai": False})
        self.assertTrue(r["sources"])
        self.assertIn("[S1]", r["report"])
        self.assertTrue(r["findings"])

    def test_unknown_citation(self):
        with self.assertRaises(ValueError):
            check_citations({"sources": [], "report": "错误 [S99]"})


if __name__ == "__main__":
    unittest.main()
