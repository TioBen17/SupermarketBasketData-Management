import logging
import tempfile
import unittest
from pathlib import Path

from src.activity_logger import ActivityLogger


class TestActivityLogger(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.log_path = Path(self._tmp.name) / "logs" / "activity.log"
        self.activity = ActivityLogger(self.log_path)

    def tearDown(self):
        # close the file handler so the temporary folder can be deleted (needed on Windows)
        for handler in list(logging.getLogger().handlers):
            logging.getLogger().removeHandler(handler)
            handler.close()
        self._tmp.cleanup()

    def read_log(self):
        for handler in logging.getLogger().handlers:
            handler.flush()
        return self.log_path.read_text(encoding="utf-8")

    def test_log_folder_is_created(self):
        self.assertTrue(self.log_path.parent.is_dir())

    def test_actions_are_written_with_details(self):
        self.activity.log_action("search", member_id=1000)
        self.assertIn("USER ACTION: search (member_id=1000)", self.read_log())

    def test_errors_include_traceback(self):
        try:
            raise ValueError("boom")
        except ValueError as exc:
            self.activity.log_error("Something failed", exc)
        log = self.read_log()
        self.assertIn("Something failed: boom", log)
        self.assertIn("Traceback", log)

    def test_errors_are_not_printed_on_screen(self):
        console = [h for h in logging.getLogger().handlers if not isinstance(h, logging.FileHandler)][0]
        record = logging.LogRecord("activity", logging.ERROR, __file__, 1, "boom", None, None)
        self.assertFalse(console.filter(record))

    def test_setting_up_twice_does_not_duplicate_lines(self):
        ActivityLogger(self.log_path)   # e.g. the app restarted in the same process
        logging.getLogger("activity").info("only once")
        self.assertEqual(self.read_log().count("only once"), 1)


if __name__ == "__main__":
    unittest.main()
