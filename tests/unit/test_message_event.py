# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from dataclasses import FrozenInstanceError, asdict, fields
from pathlib import Path
from typing import Any

import pytest

import aiowapy
import aiowapy.events
import aiowapy.events.message
from aiowapy import Client, ClientError, MessageEvent
from aiowapy.messaging.messenger import SendResult
from aiowapy.messaging.receiving import ReceivedMessage
from aiowapy.protocol.messages import ParsedMessage
from aiowapy.protocol.wabinary import Node

GROUP_JID = "120363000000000001@g.us"
USER_JID = "492222222222@s.whatsapp.net"
SENDER_JID = "493333333333@s.whatsapp.net"


class RecordingClient:
    def __init__(self, *, fail_with: Exception | None = None) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.fail_with = fail_with

    async def send_text(
        self,
        jid: str,
        text: str,
        *,
        quote: str | None = None,
        wait_for_message: bool = True,
    ) -> SendResult:
        self.calls.append(
            (
                "send_text",
                {
                    "jid": jid,
                    "text": text,
                    "quote": quote,
                    "wait_for_message": wait_for_message,
                },
            )
        )
        if self.fail_with is not None:
            raise self.fail_with
        return SendResult(message_id="out-text-1", sent=(jid,), failed=(), acked=True)

    async def send_reaction(
        self,
        chat_jid: str,
        message_id: str,
        text: str,
        *,
        sender_jid: str | None = None,
        wait_for_message: bool = False,
    ) -> SendResult:
        self.calls.append(
            (
                "send_reaction",
                {
                    "chat_jid": chat_jid,
                    "message_id": message_id,
                    "text": text,
                    "sender_jid": sender_jid,
                    "wait_for_message": wait_for_message,
                },
            )
        )
        if self.fail_with is not None:
            raise self.fail_with
        return SendResult(message_id="out-react-1", sent=(chat_jid,), failed=(), acked=False)


def test_events_package_preserves_imports_and_dataclass_properties() -> None:
    assert aiowapy.MessageEvent is MessageEvent
    assert aiowapy.events.MessageEvent is MessageEvent
    assert aiowapy.events.message.MessageEvent is MessageEvent

    # Existing positional arguments continue to work.
    event = MessageEvent(USER_JID, USER_JID, "m1", "hello", None, 100, False, False, None)
    assert event.chat_jid == USER_JID
    assert event.text == "hello"

    # Frozen and slotted.
    assert not hasattr(event, "__dict__")
    with pytest.raises(FrozenInstanceError):
        event.text = "mutated"  # type: ignore[misc]

    # Private _client binding is keyword-only.
    with pytest.raises(TypeError):
        MessageEvent(
            USER_JID,
            USER_JID,
            "m1",
            "hello",
            None,
            100,
            False,
            False,
            None,
            RecordingClient(),  # type: ignore[misc]
        )


def test_client_binding_excluded_from_repr_equality_hash_and_asdict() -> None:
    class UncopyableClient(RecordingClient):
        def __deepcopy__(self, memo: dict[int, Any]) -> Any:
            raise TypeError("cannot deepcopy live client")

        def __reduce__(self) -> Any:
            raise TypeError("cannot pickle live client")

    c1 = UncopyableClient()
    c2 = UncopyableClient()

    unbound = MessageEvent(USER_JID, USER_JID, "m1", "ping")
    bound_a = MessageEvent(USER_JID, USER_JID, "m1", "ping", _client=c1)
    bound_b = MessageEvent(USER_JID, USER_JID, "m1", "ping", _client=c2)

    assert unbound == bound_a == bound_b
    assert hash(unbound) == hash(bound_a) == hash(bound_b)
    assert "_client" not in repr(bound_a)
    assert "UncopyableClient" not in repr(bound_a)
    assert repr(unbound) == repr(bound_a)

    # Binding stays outside serialized dataclass fields so asdict never traverses the client.
    assert "_client" not in {f.name for f in fields(MessageEvent)}
    unbound_dict = asdict(unbound)
    bound_dict = asdict(bound_a)
    assert "_client" not in unbound_dict
    assert "_client" not in bound_dict
    assert bound_dict == unbound_dict


async def test_equal_events_with_unhashable_raw_keep_distinct_clients() -> None:
    c1 = RecordingClient()
    c2 = RecordingClient()
    raw = Node(tag="message", attrs={"id": "m1"})

    ev1 = MessageEvent(USER_JID, USER_JID, "m1", "ping", raw=raw, _client=c1)
    ev2 = MessageEvent(USER_JID, USER_JID, "m1", "ping", raw=raw, _client=c2)
    assert ev1 == ev2

    await ev1.answer("from 1")
    await ev2.answer("from 2")
    assert [c[1]["text"] for c in c1.calls] == ["from 1"]
    assert [c[1]["text"] for c in c2.calls] == ["from 2"]


async def test_answer_reply_and_react_in_direct_chat() -> None:
    client = RecordingClient()
    event = MessageEvent(
        chat_jid=USER_JID,
        sender_jid=USER_JID,
        message_id="msg-42",
        text="/ping",
        _client=client,
    )

    r_answer = await event.answer("hello")
    r_reply = await event.reply("pong")
    r_react = await event.react("👍")

    assert r_answer == SendResult(message_id="out-text-1", sent=(USER_JID,), failed=(), acked=True)
    assert r_reply == SendResult(message_id="out-text-1", sent=(USER_JID,), failed=(), acked=True)
    assert r_react == SendResult(message_id="out-react-1", sent=(USER_JID,), failed=(), acked=False)

    assert client.calls == [
        (
            "send_text",
            {"jid": USER_JID, "text": "hello", "quote": None, "wait_for_message": True},
        ),
        (
            "send_text",
            {"jid": USER_JID, "text": "pong", "quote": "msg-42", "wait_for_message": True},
        ),
        (
            "send_reaction",
            {
                "chat_jid": USER_JID,
                "message_id": "msg-42",
                "text": "👍",
                "sender_jid": None,
                "wait_for_message": False,
            },
        ),
    ]


async def test_group_message_targets_chat_jid_not_sender_jid() -> None:
    client = RecordingClient()
    event = MessageEvent(
        chat_jid=GROUP_JID,
        sender_jid=SENDER_JID,
        message_id="grp-99",
        text="hello team",
        _client=client,
    )

    await event.answer("announcement")
    await event.reply("got it")
    await event.react("🎉")

    assert client.calls == [
        (
            "send_text",
            {"jid": GROUP_JID, "text": "announcement", "quote": None, "wait_for_message": True},
        ),
        (
            "send_text",
            {"jid": GROUP_JID, "text": "got it", "quote": "grp-99", "wait_for_message": True},
        ),
        (
            "send_reaction",
            {
                "chat_jid": GROUP_JID,
                "message_id": "grp-99",
                "text": "🎉",
                "sender_jid": SENDER_JID,
                "wait_for_message": False,
            },
        ),
    ]


async def test_unbound_event_raises_clear_error() -> None:
    event = MessageEvent(chat_jid=USER_JID, sender_jid=USER_JID, message_id="m1", text="hi")

    with pytest.raises(RuntimeError, match="not bound to a client"):
        await event.answer("hi")
    with pytest.raises(RuntimeError, match="not bound to a client"):
        await event.reply("hi")
    with pytest.raises(RuntimeError, match="not bound to a client"):
        await event.react("👍")


async def test_errors_from_client_propagate() -> None:
    client = RecordingClient(fail_with=ClientError("disconnected"))
    event = MessageEvent(
        chat_jid=USER_JID,
        sender_jid=USER_JID,
        message_id="m1",
        text="hi",
        _client=client,
    )

    with pytest.raises(ClientError, match="disconnected"):
        await event.answer("hi")
    with pytest.raises(ClientError, match="disconnected"):
        await event.reply("hi")
    with pytest.raises(ClientError, match="disconnected"):
        await event.react("🔥")


async def test_two_independent_clients_bind_per_event(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client_a = Client(tmp_path / "a.session", auto_receipts=False)
    client_b = Client(tmp_path / "b.session", auto_receipts=False)

    calls_a: list[tuple[str, str, str | None]] = []
    calls_b: list[tuple[str, str, str | None]] = []

    async def fake_send_a(
        jid: str, text: str, *, quote: str | None = None, wait_for_message: bool = True
    ) -> SendResult:
        calls_a.append((jid, text, quote))
        return SendResult(message_id="a-out", sent=(jid,), failed=(), acked=True)

    async def fake_send_b(
        jid: str, text: str, *, quote: str | None = None, wait_for_message: bool = True
    ) -> SendResult:
        calls_b.append((jid, text, quote))
        return SendResult(message_id="b-out", sent=(jid,), failed=(), acked=True)

    async def noop_record(_received: ReceivedMessage) -> None:
        return None

    monkeypatch.setattr(client_a, "send_text", fake_send_a)
    monkeypatch.setattr(client_b, "send_text", fake_send_b)
    monkeypatch.setattr(client_a, "_record_incoming", noop_record)
    monkeypatch.setattr(client_b, "_record_incoming", noop_record)

    captured_a: list[MessageEvent] = []
    captured_b: list[MessageEvent] = []
    monkeypatch.setattr(client_a, "_emit", lambda ev: captured_a.append(ev))
    monkeypatch.setattr(client_b, "_emit", lambda ev: captured_b.append(ev))

    class FakeReceiver:
        def __init__(self, msg: ReceivedMessage) -> None:
            self._msg = msg

        async def receive(self, _node: Node) -> ReceivedMessage:
            return self._msg

    msg_a = ReceivedMessage(
        chat_jid=USER_JID,
        sender_jid=USER_JID,
        device_jid=USER_JID,
        message_id="id-a",
        text="from a",
        prekey=False,
        timestamp=1,
        parsed=ParsedMessage(text="from a"),
    )
    msg_b = ReceivedMessage(
        chat_jid=GROUP_JID,
        sender_jid=SENDER_JID,
        device_jid=SENDER_JID,
        message_id="id-b",
        text="from b",
        prekey=False,
        timestamp=2,
        parsed=ParsedMessage(text="from b"),
    )
    client_a._receiver = FakeReceiver(msg_a)  # type: ignore[assignment]
    client_b._receiver = FakeReceiver(msg_b)  # type: ignore[assignment]

    node = Node(tag="message", attrs={})
    await client_a._handle_message(node)
    await client_b._handle_message(node)

    assert len(captured_a) == 1 and len(captured_b) == 1

    res_a = await captured_a[0].reply("pong from a")
    res_b = await captured_b[0].answer("hello from b")

    assert res_a.message_id == "a-out"
    assert res_b.message_id == "b-out"
    assert calls_a == [(USER_JID, "pong from a", "id-a")]
    assert calls_b == [(GROUP_JID, "hello from b", None)]
