"""Sets up application logging and records what the user does."""

import logging
from pathlib import Path


class ActivityLogger:
    """Writes a log file of everything the application does.

    - The log FILE gets every message (INFO and above), with timestamps,
      including full error tracebacks for debugging.
    - The CONSOLE only shows warnings and errors, so the menu stays readable.
    """

    LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"

    def __init__(self, log_file, level=logging.INFO):
        self._log_file = Path(log_file)
        self._log_file.parent.mkdir(parents=True, exist_ok=True)

        root = logging.getLogger()
        root.setLevel(level)
        # Remove handlers from earlier set-ups so messages are not written twice
        for handler in list(root.handlers):
            root.removeHandler(handler)
            handler.close()

        file_handler = logging.FileHandler(self._log_file, encoding="utf-8")
        file_handler.setLevel(level)
        file_handler.setFormatter(logging.Formatter(self.LOG_FORMAT))
        root.addHandler(file_handler)

        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.WARNING)
        console_handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
        # the 'activity' logger (user actions, error tracebacks) goes to the file only;
        # the menu already shows the user a short, friendly message
        console_handler.addFilter(lambda record: record.name != "activity")
        root.addHandler(console_handler)

        # Libraries that are very chatty at INFO level
        logging.getLogger("matplotlib").setLevel(logging.WARNING)

        self._logger = logging.getLogger("activity")

    @property
    def log_file(self):
        return self._log_file

    def log_action(self, action, **details):
        """Record a user action, e.g. log_action("search", member_id=1000)."""
        detail_text = ", ".join(f"{key}={value!r}" for key, value in details.items())
        self._logger.info("USER ACTION: %s %s", action, f"({detail_text})" if detail_text else "")

    def log_error(self, message, exc):
        """Record an error with its full traceback (file only)."""
        self._logger.error("%s: %s", message, exc, exc_info=exc)