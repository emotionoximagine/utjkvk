from __future__ import annotations

from pathlib import Path
from typing import get_args

import mypy.api
import pytest

import aiowapy
from aiowapy import MediaType, MediaTypeLike, MessageEvent
from aiowapy.client import default_mime_type
from aiowapy.enums import MediaTypeLiteral, normalize_media_type
from aiowapy.models import (
    MEDIA_AUDIO,
    MEDIA_DOCUMENT,
    MEDIA_IMAGE,
    MEDIA_PTT,
    MEDIA_STICKER,
    MEDIA_VIDEO,
    MediaInfo,
    media_from_dict,
    media_to_dict,
)
from aiowapy.protocol.messages import encode_media, parse_message
from aiowapy.router import F


def _sample_media(media_type: MediaType | str = "image", *, is_ptt: bool = False) -> MediaInfo:
    return MediaInfo(
        media_type=media_type,
        mime_type="image/jpeg" if media_type == "image" else "application/octet-stream",
        url="https://mmg.whatsapp.net/v/t62.7118-24/abc",
        direct_path="/v/t62.7118-24/abc",
        media_key=b"\x01" * 32,
        file_sha256=b"\x02" * 32,
        file_enc_sha256=b"\x03" * 32,
        file_length=123,
        is_ptt=is_ptt,
    )


def test_enum_literal_and_constant_parity() -> None:
    expected = {
        MEDIA_IMAGE,
        MEDIA_VIDEO,
        MEDIA_AUDIO,
        MEDIA_PTT,
        MEDIA_DOCUMENT,
        MEDIA_STICKER,
    }
    enum_values = {member.value for member in MediaType}
    literal_values = set(get_args(MediaTypeLiteral))

    assert enum_values == expected
    assert literal_values == expected
    assert MediaType.IMAGE == MEDIA_IMAGE == "image"
    assert type(MEDIA_IMAGE) is str
    assert aiowapy.MediaType is MediaType
    assert aiowapy.MediaTypeLike == MediaTypeLike


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("image", MediaType.IMAGE),
        ("video", MediaType.VIDEO),
        ("audio", MediaType.AUDIO),
        ("ptt", MediaType.PTT),
        ("document", MediaType.DOCUMENT),
        ("sticker", MediaType.STICKER),
        (MediaType.IMAGE, MediaType.IMAGE),
    ],
)
def test_media_info_normalizes_known_types(raw: str, expected: MediaType) -> None:
    info = _sample_media(raw)
    assert info.media_type is expected
    assert isinstance(info.media_type, MediaType)

    as_dict = media_to_dict(info)
    assert as_dict["media_type"] == expected.value
    assert type(as_dict["media_type"]) is str

    restored = media_from_dict(as_dict)
    assert restored.media_type is expected


@pytest.mark.parametrize("unknown", ["md-msg-hist", "md-app-state", "future-media-v2"])
def test_unknown_inbound_media_type_preserved(unknown: str) -> None:
    assert normalize_media_type(unknown) == unknown
    assert type(normalize_media_type(unknown)) is str

    info = _sample_media(unknown)
    assert info.media_type == unknown
    assert type(info.media_type) is str
    assert media_from_dict(media_to_dict(info)).media_type == unknown


@pytest.mark.parametrize(
    ("media_type", "expected"),
    [
        (MediaType.IMAGE, "image/jpeg"),
        ("image", "image/jpeg"),
        (MediaType.VIDEO, "video/mp4"),
        ("video", "video/mp4"),
        (MediaType.AUDIO, "audio/ogg"),
        ("audio", "audio/ogg"),
        (MediaType.PTT, "audio/ogg; codecs=opus"),
        ("ptt", "audio/ogg; codecs=opus"),
        (MediaType.DOCUMENT, "application/octet-stream"),
        ("document", "application/octet-stream"),
        (MediaType.STICKER, "image/webp"),
        ("sticker", "image/webp"),
    ],
)
def test_default_mime_type_accepts_enum_and_literal(
    media_type: MediaTypeLike, expected: str
) -> None:
    assert default_mime_type(media_type) == expected


def test_media_filter_matches_enum_and_literal() -> None:
    image_event = MessageEvent(
        chat_jid="123@s.whatsapp.net",
        sender_jid="123@s.whatsapp.net",
        message_id="m1",
        timestamp=1,
        media=_sample_media("image"),
    )
    video_event = MessageEvent(
        chat_jid="123@s.whatsapp.net",
        sender_jid="123@s.whatsapp.net",
        message_id="m2",
        timestamp=2,
        media=_sample_media(MediaType.VIDEO),
    )

    assert F.media(MediaType.IMAGE)(image_event) is True
    assert F.media("image")(image_event) is True
    assert F.media()(image_event) is True
    assert F.media(MediaType.VIDEO)(image_event) is False
    assert F.media("video")(image_event) is False
    assert F.media(MediaType.VIDEO)(video_event) is True
    assert F.media("video")(video_event) is True


@pytest.mark.parametrize(
    ("media_type", "is_ptt"),
    [
        (MediaType.IMAGE, False),
        (MediaType.VIDEO, False),
        (MediaType.AUDIO, False),
        (MediaType.PTT, True),
        (MediaType.DOCUMENT, False),
        (MediaType.STICKER, False),
    ],
)
def test_protocol_media_round_trip_normalizes_to_enum(media_type: MediaType, is_ptt: bool) -> None:
    original = _sample_media(media_type.value, is_ptt=is_ptt)
    encoded = encode_media(original)
    decoded = parse_message(encoded)

    assert decoded.media is not None
    assert decoded.media.media_type is media_type


def test_mypy_accepts_valid_inputs_and_rejects_typos(tmp_path: Path) -> None:
    valid_file = tmp_path / "valid_media.py"
    valid_file.write_text(
        "\n".join(
            [
                "from aiowapy import Client, F, MediaType",
                "from aiowapy.client import default_mime_type",
                "async def ok(c: Client) -> None:",
                '    await c.send_media("1@s.whatsapp.net", b"x", MediaType.IMAGE)',
                '    await c.send_media("1@s.whatsapp.net", b"x", "image")',
                "    _ = F.media(MediaType.VIDEO)",
                '    _ = F.media("video")',
                "    _ = F.media(None)",
                "    _ = F.media()",
                "    _ = default_mime_type(MediaType.PTT)",
                '    _ = default_mime_type("ptt")',
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    invalid_file = tmp_path / "invalid_media.py"
    invalid_file.write_text(
        "\n".join(
            [
                "from aiowapy import Client, F",
                "from aiowapy.client import default_mime_type",
                "async def bad(c: Client) -> None:",
                '    await c.send_media("1@s.whatsapp.net", b"x", "imge")',
                '    _ = F.media("vidoe")',
                '    _ = default_mime_type("documnt")',
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    cache_dir = str(tmp_path / ".mypy_cache")
    stdout_ok, stderr_ok, rc_ok = mypy.api.run(
        ["--strict", "--cache-dir", cache_dir, str(valid_file)]
    )
    assert rc_ok == 0, f"valid snippet failed mypy:\n{stdout_ok}\n{stderr_ok}"

    stdout_bad, _stderr_bad, rc_bad = mypy.api.run(
        ["--strict", "--cache-dir", cache_dir, str(invalid_file)]
    )
    assert rc_bad != 0, "mypy unexpectedly accepted media_type typos"
    assert stdout_bad.count("[arg-type]") == 3
    assert "'imge'" in stdout_bad
    assert "'vidoe'" in stdout_bad
    assert "'documnt'" in stdout_bad
