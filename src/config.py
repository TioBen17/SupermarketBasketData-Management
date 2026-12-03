"""Loads and validates application settings from config.ini."""

import configparser
import logging
from pathlib import Path

from src.exceptions import ConfigError

# Project root = the folder that contains src/
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.ini"


class AppConfig:
    """Read-only access to the settings in config.ini.

    The file is validated as soon as it is loaded, so any problem is
    reported once at start-up rather than failing later in the program.
    Relative paths are resolved from the folder containing the config file.
    """

    # Every section and key the application needs in order to run
    REQUIRED_SETTINGS = {
        "paths": ["raw_data", "database", "output_dir", "log_file"],
        "data": ["date_format", "required_columns"],
        "analytics": ["top_k"],
        "logging": ["level"],
    }

    VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}

    def __init__(self, config_path=DEFAULT_CONFIG_PATH):
        self._config_path = Path(config_path)
        self._base_dir = self._config_path.parent
        # interpolation=None: otherwise configparser treats '%' as special
        # and crashes on the date format '%d/%m/%Y'
        self._parser = configparser.ConfigParser(interpolation=None)

        if not self._config_path.is_file():
            raise ConfigError(f"Config file not found: {self._config_path}")

        try:
            self._parser.read(self._config_path, encoding="utf-8")
        except configparser.Error as exc:
            raise ConfigError(f"Could not read config file: {exc}") from exc

        self._validate()

    def _validate(self):
        """Check every required setting exists and has a sensible value."""
        for section, keys in self.REQUIRED_SETTINGS.items():
            if not self._parser.has_section(section):
                raise ConfigError(f"Missing section [{section}] in config file")
            for key in keys:
                value = self._parser.get(section, key, fallback="").strip()
                if not value:
                    raise ConfigError(f"Missing or empty setting '{key}' in [{section}]")

        # Reading these properties runs their own checks
        _ = self.top_k
        _ = self.log_level
        if not self.required_columns:
            raise ConfigError("'required_columns' must list at least one column")

    def _resolve_path(self, key):
        """Turn a path setting into an absolute path."""
        return (self._base_dir / self._parser.get("paths", key)).resolve()

    # ---- Paths ----
    @property
    def raw_data_path(self):
        return self._resolve_path("raw_data")

    @property
    def database_path(self):
        return self._resolve_path("database")

    @property
    def output_dir(self):
        return self._resolve_path("output_dir")

    @property
    def log_file(self):
        return self._resolve_path("log_file")

    # ---- Data settings ----
    @property
    def date_format(self):
        return self._parser.get("data", "date_format").strip()

    @property
    def required_columns(self):
        raw = self._parser.get("data", "required_columns")
        return [col.strip() for col in raw.split(",") if col.strip()]

    # ---- Analytics settings ----
    @property
    def top_k(self):
        raw = self._parser.get("analytics", "top_k").strip()
        try:
            value = int(raw)
        except ValueError as exc:
            raise ConfigError(f"'top_k' must be a whole number, got '{raw}'") from exc
        if value < 1:
            raise ConfigError(f"'top_k' must be at least 1, got {value}")
        return value

    # ---- Logging settings ----
    @property
    def log_level(self):
        level = self._parser.get("logging", "level").strip().upper()
        if level not in self.VALID_LOG_LEVELS:
            raise ConfigError(
                f"Invalid log level '{level}'. Choose from: {sorted(self.VALID_LOG_LEVELS)}"
            )
        return getattr(logging, level)

    def __str__(self):
        return (
            "AppConfig(\n"
            f"  raw data : {self.raw_data_path}\n"
            f"  database : {self.database_path}\n"
            f"  outputs  : {self.output_dir}\n"
            f"  top_k    : {self.top_k}\n"
            ")"
        )