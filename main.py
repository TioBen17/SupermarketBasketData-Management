"""Supermarket Basket Data Management and AI-Ready Analytics System.

Start the application from the project root:
    python main.py
"""

import sys

from src.activity_logger import ActivityLogger
from src.config import AppConfig
from src.exceptions import ConfigError
from src.user_interface import UserInterface


def main():
    try:
        config = AppConfig()
    except ConfigError as exc:
        print(f"Configuration error: {exc}")
        return 1

    activity = ActivityLogger(config.log_file, config.log_level)
    activity.log_action("start")

    try:
        UserInterface(config, activity).run()
    except KeyboardInterrupt:
        print("\nStopped by user.")
        activity.log_action("interrupted")
    return 0


if __name__ == "__main__":
    sys.exit(main())