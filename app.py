"""Gunicorn entry point compatibility module.

Both `gunicorn app:app` and `gunicorn server:app` are supported.
"""
from server import app

__all__ = ["app"]
