# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from pathlib import Path

from aiowapy.store import SessionStore

PEER = "10000000000@s.whatsapp.net"


async def test_two_session_files_keep_same_peer_isolated(tmp_path: Path) -> None:
    first_path = tmp_path / "first.session"
    second_path = tmp_path / "second.session"

    first = SessionStore(first_path)
    second = SessionStore(second_path)
    await first.open()
    await second.open()
    try:
        await first.upsert_peer(PEER, "user", push_name="First account")
        await second.upsert_peer(PEER, "user", push_name="Second account")

        first_row = await first.get_peer(PEER)
        second_row = await second.get_peer(PEER)

        assert first_row is not None
        assert second_row is not None
        assert first_row["push_name"] == "First account"
        assert second_row["push_name"] == "Second account"
    finally:
        await first.close()
        await second.close()

    reopened_first = SessionStore(first_path)
    reopened_second = SessionStore(second_path)
    await reopened_first.open()
    await reopened_second.open()
    try:
        first_row = await reopened_first.get_peer(PEER)
        second_row = await reopened_second.get_peer(PEER)

        assert first_row is not None
        assert second_row is not None
        assert first_row["push_name"] == "First account"
        assert second_row["push_name"] == "Second account"

        await reopened_first.upsert_peer(PEER, "user", push_name="First account updated")

        updated_first_row = await reopened_first.get_peer(PEER)
        unchanged_second_row = await reopened_second.get_peer(PEER)

        assert updated_first_row is not None
        assert unchanged_second_row is not None
        assert updated_first_row["push_name"] == "First account updated"
        assert unchanged_second_row["push_name"] == "Second account"
    finally:
        await reopened_first.close()
        await reopened_second.close()
