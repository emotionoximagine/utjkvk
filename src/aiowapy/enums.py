# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from enum import StrEnum
from typing import Literal


class MediaType(StrEnum):
    """WhatsApp media categories accepted by public send and filter APIs."""

    IMAGE = "image"
    VIDEO = "video"
    AUDIO = "audio"
    PTT = "ptt"
    DOCUMENT = "document"
    STICKER = "sticker"


MediaTypeLiteral = Literal["image", "video", "audio", "ptt", "document", "sticker"]
MediaTypeLike = MediaType | MediaTypeLiteral

_MEDIA_BY_VALUE: dict[str, MediaType] = {member.value: member for member in MediaType}


def normalize_media_type(value: str) -> MediaType | str:
    """Return the matching ``MediaType`` for known wire strings, leaving unknown values intact."""
    if isinstance(value, MediaType):
        return value
    return _MEDIA_BY_VALUE.get(value, value)


__all__ = ["MediaType", "MediaTypeLike", "MediaTypeLiteral", "normalize_media_type"]
