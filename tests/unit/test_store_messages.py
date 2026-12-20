from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from aiowapy.store import SessionStore

CHAT = "491234567890@s.whatsapp.net"
GROUP = "120363000000000001@g.us"


@pytest.fixture
async def store(tmp_path: Path):
    instance = SessionStore(tmp_path / "bot.session")
    await instance.open()
    try:
        yield instance
    finally:
        await instance.close()


async def test_peer_is_created_and_refined(store: SessionStore) -> None:
    await store.upsert_peer(CHAT, "user")
    await store.upsert_peer(CHAT, "user", push_name="Alice")
    row = await store.get_peer(CHAT)
    assert row is not None
    assert row["push_name"] == "Alice"
    assert row["kind"] == "user"


async def test_peer_values_are_not_wiped_by_none(store: SessionStore) -> None:
    await store.upsert_peer(CHAT, "user", push_name="Alice", phone="491234567890")
    await store.upsert_peer(CHAT, "user")
    row = await store.get_peer(CHAT)
    assert row is not None
    assert row["push_name"] == "Alice"
    assert row["phone"] == "491234567890"


async def test_contact_name_wins_over_push_name(store: SessionStore) -> None:
    await store.upsert_peer(CHAT, "user", push_name="Alice")
    await store.upsert_peer(CHAT, "user", contact_name="Mom")
    row = await store.get_peer(CHAT)
    assert row is not None
    assert row["push_name"] == "Alice"
    assert row["contact_name"] == "Mom"


async def test_list_peers_filters_by_kind(store: SessionStore) -> None:
    await store.upsert_peer(CHAT, "user")
    await store.upsert_peer(GROUP, "group", subject="Team")
    users = await store.list_peers("user")
    groups = await store.list_peers("group")
    assert [row["jid"] for row in users] == [CHAT]
    assert [row["jid"] for row in groups] == [GROUP]
    assert len(await store.list_peers()) == 2


async def test_list_peers_applies_a_bounded_limit(store: SessionStore) -> None:
    peers = [f"4910000000{index:02d}@s.whatsapp.net" for index in range(5)]
    for jid in peers:
        await store.upsert_peer(jid, "user")
    await store.upsert_peer(GROUP, "group", subject="Team")

    # Every peer shares a last_update_on second, so jid breaks the ties.
    everything = await store.list_peers()
    assert len(everything) == 6

    bounded = await store.list_peers(limit=2)
    assert [row["jid"] for row in bounded] == [row["jid"] for row in everything[:2]]

    bounded_users = await store.list_peers("user", limit=2)
    expected_users = [row["jid"] for row in everything if row["kind"] == "user"][:2]
    assert [row["jid"] for row in bounded_users] == expected_users

    assert await store.list_peers(limit=0) == []

    with pytest.raises(ValueError):
        await store.list_peers(limit=-1)
    with pytest.raises(ValueError):
        await store.list_peers("user", limit=-1)


async def test_messages_are_stored_newest_first(store: SessionStore) -> None:
    for index in range(5):
        await store.save_message(
            CHAT,
            f"M{index}",
            sender_jid=CHAT,
            timestamp=1000 + index,
            text=f"text {index}",
        )
    rows = await store.get_messages(CHAT)
    assert [row["message_id"] for row in rows] == ["M4", "M3", "M2", "M1", "M0"]


async def test_messages_support_paging_and_limit(store: SessionStore) -> None:
    for index in range(5):
        await store.save_message(CHAT, f"M{index}", timestamp=1000 + index, text=str(index))
    page = await store.get_messages(CHAT, limit=2, before_timestamp=1003)
    assert [row["message_id"] for row in page] == ["M2", "M1"]


async def test_messages_page_losslessly_across_tied_timestamps(store: SessionStore) -> None:
    await store.save_message(CHAT, "A", timestamp=100, text="1")
    await store.save_message(CHAT, "B", timestamp=100, text="2")
    await store.save_message(CHAT, "C", timestamp=100, text="3")
    await store.save_message(CHAT, "OLD-2", timestamp=99, text="4")
    await store.save_message(CHAT, "OLD-1", timestamp=98, text="5")

    seen: list[str] = []
    before_timestamp: int | None = None
    before_message_id: str | None = None
    while True:
        page = await store.get_messages(
            CHAT,
            limit=2,
            before_timestamp=before_timestamp,
            before_message_id=before_message_id,
        )
        if not page:
            break
        seen.extend(row["message_id"] for row in page)
        before_timestamp = page[-1]["timestamp"]
        before_message_id = page[-1]["message_id"]

    assert seen == ["C", "B", "A", "OLD-2", "OLD-1"]


async def test_get_messages_rejects_message_cursor_without_timestamp(store: SessionStore) -> None:
    with pytest.raises(ValueError, match="before_timestamp"):
        await store.get_messages(CHAT, before_message_id="M1")


async def test_message_saved_twice_is_updated(store: SessionStore) -> None:
    await store.save_message(CHAT, "M1", timestamp=1, text="first", outgoing=False)
    await store.save_message(CHAT, "M1", timestamp=1, text="edited", outgoing=True)
    row = await store.get_message(CHAT, "M1")
    assert row is not None
    assert row["text"] == "edited"
    assert row["outgoing"] == 1


async def test_media_roundtrip_through_json(store: SessionStore) -> None:
    import json

    from aiowapy.models import MEDIA_IMAGE, MediaInfo, media_from_dict, media_to_dict

    info = MediaInfo(
        media_type=MEDIA_IMAGE,
        mime_type="image/jpeg",
        url="https://mmg.example/x",
        direct_path="/v/t62/x",
        media_key=b"k" * 32,
        file_sha256=b"a" * 32,
        file_enc_sha256=b"b" * 32,
        file_length=10,
        caption="hi",
    )
    await store.save_message(CHAT, "M1", timestamp=1, media_json=json.dumps(media_to_dict(info)))
    row = await store.get_message(CHAT, "M1")
    assert row is not None
    restored = media_from_dict(json.loads(row["media_json"]))
    assert restored == info


async def test_list_chats_orders_by_last_message(store: SessionStore) -> None:
    await store.upsert_peer(CHAT, "user")
    await store.upsert_peer(GROUP, "group")
    await store.save_message(CHAT, "M1", timestamp=100)
    await store.save_message(GROUP, "M2", timestamp=200)
    await store.save_message(GROUP, "M3", timestamp=300)
    chats = await store.list_chats()
    assert [row["jid"] for row in chats] == [GROUP, CHAT]
    assert chats[0]["last_message_at"] == 300
    assert chats[0]["total"] == 2


async def test_delete_messages_keeps_the_peer(store: SessionStore) -> None:
    await store.upsert_peer(CHAT, "user")
    await store.save_message(CHAT, "M1", timestamp=1)
    await store.delete_messages(CHAT)
    assert await store.get_messages(CHAT) == []
    assert await store.get_peer(CHAT) is not None


async def test_delete_messages_clears_reactions_for_chat_only(tmp_path: Path) -> None:
    path = tmp_path / "bot.session"
    first = SessionStore(path)
    await first.open()
    try:
        await first.upsert_peer(CHAT, "user", push_name="Alice")
        await first.upsert_peer(GROUP, "group", subject="Team")
        await first.save_message(CHAT, "SHARED", timestamp=1, text="hello")
        await first.save_message(GROUP, "SHARED", timestamp=2, text="group hello")
        await first.set_reaction(CHAT, "SHARED", CHAT, "\U0001f44d", timestamp=3)
        await first.set_reaction(GROUP, "SHARED", CHAT, "\u2764\ufe0f", timestamp=4)

        await first.delete_messages(CHAT)
        await first.delete_messages(CHAT)
    finally:
        await first.close()

    reopened = SessionStore(path)
    await reopened.open()
    try:
        assert await reopened.get_messages(CHAT) == []
        assert await reopened.list_reactions(CHAT, "SHARED") == []
        assert await reopened.get_peer(CHAT) is not None
        assert len(await reopened.get_messages(GROUP)) == 1
        group_reactions = await reopened.list_reactions(GROUP, "SHARED")
        assert len(group_reactions) == 1
        assert group_reactions[0]["text"] == "\u2764\ufe0f"
    finally:
        await reopened.close()


async def test_peer_survives_reopening(tmp_path: Path) -> None:
    path = tmp_path / "bot.session"
    first = SessionStore(path)
    await first.open()
    await first.upsert_peer(CHAT, "user", contact_name="Mom")
    await first.save_message(CHAT, "M1", timestamp=5, text="hi")
    await first.close()

    second = SessionStore(path)
    await second.open()
    try:
        peer = await second.get_peer(CHAT)
        assert peer is not None and peer["contact_name"] == "Mom"
        messages = await second.get_messages(CHAT)
        assert messages[0]["text"] == "hi"
    finally:
        await second.close()


async def test_lid_mappings(store: SessionStore) -> None:
    await store.put_lid_mapping(CHAT, "11111@lid")
    assert await store.get_lid(CHAT) == "11111@lid"
    assert await store.get_pn("11111@lid") == CHAT
    assert await store.list_lid_mappings() == {CHAT: "11111@lid"}
    assert await store.get_lid("99999@s.whatsapp.net") is None


async def test_replacing_lid_mapping_preserves_other_mappings(store: SessionStore) -> None:
    other = "55555@s.whatsapp.net"
    await store.put_lid_mapping(CHAT, "11111@lid")
    await store.put_lid_mapping(other, "33333@lid")
    assert await store.get_pn("11111@lid") == CHAT

    await store.put_lid_mapping(CHAT, "22222@lid")

    assert await store.get_lid(CHAT) == "22222@lid"
    assert await store.get_pn("11111@lid") is None
    assert await store.get_pn("22222@lid") == CHAT
    assert await store.get_pn("33333@lid") == other
    assert await store.list_lid_mappings() == {CHAT: "22222@lid", other: "33333@lid"}


async def test_revoked_message_stays_cleared_when_saved_again(store: SessionStore) -> None:
    await store.save_message(CHAT, "M1", timestamp=1, text="secret")
    await store.mark_message_deleted(CHAT, "M1")
    await store.save_message(CHAT, "M1", timestamp=1, text="secret")
    await store.update_message_text(CHAT, "M1", "edited secret")
    row = await store.get_message(CHAT, "M1")
    assert row is not None
    assert row["text"] is None, f"revoked text came back: {row['text']!r}"


async def test_revocation_before_first_save_clears_content(store: SessionStore) -> None:
    await store.mark_message_deleted(CHAT, "M1")
    await store.save_message(CHAT, "M1", timestamp=1, text="secret", media_json='{"url": "x"}')
    row = await store.get_message(CHAT, "M1")
    assert row is not None
    assert row["text"] is None
    assert row["media_json"] is None


async def test_replay_clears_stale_content_of_revoked_row(tmp_path: Path) -> None:
    path = tmp_path / "bot.session"
    store = SessionStore(path)
    await store.open()
    try:
        # A row written before the revocation marker existed: content plus the marker.
        await store.save_message(CHAT, "M1", timestamp=1, text="secret", media_json='{"url": "x"}')
        raw = sqlite3.connect(path)
        try:
            raw.execute(
                "INSERT INTO deleted_messages (chat_jid, message_id) VALUES (?, ?)",
                (CHAT, "M1"),
            )
            raw.commit()
        finally:
            raw.close()
        await store.save_message(CHAT, "M1", timestamp=1, text=None, media_json=None)
        row = await store.get_message(CHAT, "M1")
        assert row is not None
        assert row["text"] is None
        assert row["media_json"] is None
    finally:
        await store.close()


async def test_partial_save_keeps_existing_text_and_media(store: SessionStore) -> None:
    await store.save_message(CHAT, "M1", timestamp=1, text="hello", media_json='{"url": "x"}')
    await store.save_message(CHAT, "M1", sender_jid=CHAT)
    row = await store.get_message(CHAT, "M1")
    assert row is not None
    assert row["text"] == "hello"
    assert row["media_json"] == '{"url": "x"}'


async def test_late_edit_after_revocation_is_ignored(store: SessionStore) -> None:
    await store.save_message(CHAT, "M1", timestamp=1, text="secret")
    await store.mark_message_deleted(CHAT, "M1")
    await store.update_message_text(CHAT, "M1", "edited secret")
    row = await store.get_message(CHAT, "M1")
    assert row is not None
    assert row["text"] is None


async def test_revocation_persists_across_reopening(tmp_path: Path) -> None:
    path = tmp_path / "bot.session"
    first = SessionStore(path)
    await first.open()
    try:
        await first.save_message(CHAT, "M1", timestamp=1, text="secret")
        await first.mark_message_deleted(CHAT, "M1")
    finally:
        await first.close()

    reopened = SessionStore(path)
    await reopened.open()
    try:
        await reopened.save_message(CHAT, "M1", timestamp=1, text="secret")
        await reopened.update_message_text(CHAT, "M1", "edited secret")
        row = await reopened.get_message(CHAT, "M1")
        assert row is not None
        assert row["text"] is None
        assert await reopened.is_message_deleted(CHAT, "M1")
    finally:
        await reopened.close()


async def test_revocation_does_not_affect_other_chat_with_same_id(store: SessionStore) -> None:
    await store.save_message(CHAT, "SHARED", timestamp=1, text="secret")
    await store.save_message(GROUP, "SHARED", timestamp=2, text="group text")
    await store.mark_message_deleted(CHAT, "SHARED")
    await store.save_message(GROUP, "SHARED", timestamp=2, text="group text")
    await store.update_message_text(GROUP, "SHARED", "group edited")
    group_row = await store.get_message(GROUP, "SHARED")
    assert group_row is not None
    assert group_row["text"] == "group edited"
    assert not await store.is_message_deleted(GROUP, "SHARED")
