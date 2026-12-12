import unittest
from pathlib import Path

from src.config import AppConfig

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")

try:
    from streamlit.testing.v1 import AppTest
    STREAMLIT_INSTALLED = True
except ImportError:
    STREAMLIT_INSTALLED = False


@unittest.skipUnless(STREAMLIT_INSTALLED, "streamlit is not installed")
@unittest.skipUnless(AppConfig().database_path.is_file(), "database not built yet")
class TestDashboard(unittest.TestCase):

    def run_app(self):
        return AppTest.from_file(APP_PATH, default_timeout=120).run()

    def metric(self, at, label):
        return next(m.value for m in at.metric if m.label == label)

    def test_app_starts_without_errors(self):
        at = self.run_app()
        self.assertEqual(len(at.exception), 0)
        self.assertEqual([t.label for t in at.tabs],
                         ["Overview", "Items & members", "Trends", "Recommendations",
                          "Search & manage", "Export"])

    def test_member_filter(self):
        at = self.run_app()
        at.sidebar.text_input[0].input("1000").run()
        self.assertEqual(self.metric(at, "Members"), "1")

    def test_invalid_member_shows_error(self):
        at = self.run_app()
        at.sidebar.text_input[0].input("abc").run()
        self.assertIn("Member number must be a whole number.", [e.value for e in at.error])

    def test_switching_ranking_keeps_working(self):
        at = self.run_app()
        rank_by = next(r for r in at.radio if r.label == "Rank by")
        for metric in ("count", "confidence", "lift"):
            rank_by.set_value(metric).run()
            self.assertEqual(len(at.exception), 0, metric)


if __name__ == "__main__":
    unittest.main()