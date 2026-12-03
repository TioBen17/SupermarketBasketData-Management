"""Custom exceptions for the basket system.

All exceptions inherit from BasketSystemError, so the user interface can
catch every application error in one place while still letting each part
of the system raise a specific, meaningful error.
"""


class BasketSystemError(Exception):
    """Base class for all errors raised by this application."""


class ConfigError(BasketSystemError):
    """Raised when config.ini is missing, unreadable or has invalid values."""


class DataValidationError(BasketSystemError):
    """Raised when the dataset is missing columns or contains unusable data."""


class DatabaseError(BasketSystemError):
    """Raised when a database operation fails."""


class MemberNotFoundError(BasketSystemError):
    """Raised when a requested member number does not exist."""


class ItemNotFoundError(BasketSystemError):
    """Raised when a requested item does not exist in the data or graph."""


class BasketNotFoundError(BasketSystemError):
    """Raised when a requested basket does not exist."""

