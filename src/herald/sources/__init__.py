"""Source plugins. Importing this package registers every plugin type."""

from . import google_news, hackernews, rss  # noqa: F401
from .base import SOURCES, Source, register

__all__ = ["SOURCES", "Source", "register"]
