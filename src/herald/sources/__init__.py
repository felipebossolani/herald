"""Source plugins. Importing this package registers every plugin type."""

from . import community, google_news, hackernews, html_list, official, rss  # noqa: F401
from .base import SOURCES, Source, register

__all__ = ["SOURCES", "Source", "register"]
