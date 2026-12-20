# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Exception hierarchy for aiowapy."""

from __future__ import annotations


class WapyError(Exception):
    """Base class for all library errors."""


class StoreError(WapyError):
    """Session store error."""


class StoreNotOpenError(StoreError):
    """Store is used before open() or after close()."""
