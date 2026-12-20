# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import weakref
from dataclasses import InitVar, dataclass, field
from typing import TYPE_CHECKING, Protocol

from aiowapy.protocol.media import MediaInfo
from aiowapy.protocol.wabinary import Node

if TYPE_CHECKING:
    from aiowapy.messaging.messenger import SendResult


class _MessageClient(Protocol):
    async def send_text(
        self,
        jid: str,
        text: str,
        *,
        quote: str | None = None,
        wait_for_message: bool = True,
    ) -> SendResult: ...

    async def send_reaction(
        self,
        chat_jid: str,
        message_id: str,
        text: str,
        *,
        sender_jid: str | None = None,
        wait_for_message: bool = False,
    ) -> SendResult: ...


_EVENT_CLIENTS: dict[int, tuple[weakref.ref[MessageEvent], _MessageClient]] = {}


def _discard_client(key: int, ref: weakref.ref[MessageEvent]) -> None:
    entry = _EVENT_CLIENTS.get(key)
    if entry is not None and entry[0] is ref:
        _EVENT_CLIENTS.pop(key, None)


@dataclass(frozen=True, slots=True, weakref_slot=True)
class MessageEvent:
    """A decrypted incoming message: text, an attachment, or both."""

    chat_jid: str
    sender_jid: str
    message_id: str
    text: str | None = None
    media: MediaInfo | None = None
    timestamp: int | None = None
    from_me: bool = False
    sender_key: bool = False
    raw: Node | None = None
    _client: InitVar[_MessageClient | None] = field(default=None, kw_only=True)

    def __post_init__(self, _client: _MessageClient | None) -> None:
        if _client is not None:
            key = id(self)
            ref = weakref.ref(self)
            _EVENT_CLIENTS[key] = (ref, _client)
            weakref.finalize(self, _discard_client, key, ref)

    def _require_client(self) -> _MessageClient:
        entry = _EVENT_CLIENTS.get(id(self))
        if entry is not None and entry[0]() is self:
            return entry[1]
        raise RuntimeError(
            "MessageEvent is not bound to a client; construct it via Client or pass _client"
        )

    async def answer(self, text: str, *, wait_for_message: bool = True) -> SendResult:
        """Send a text message to the same chat without quoting this message."""
        return await self._require_client().send_text(
            self.chat_jid,
            text,
            wait_for_message=wait_for_message,
        )

    async def reply(self, text: str, *, wait_for_message: bool = True) -> SendResult:
        """Send a text message to the same chat quoting this message."""
        return await self._require_client().send_text(
            self.chat_jid,
            text,
            quote=self.message_id,
            wait_for_message=wait_for_message,
        )

    async def react(self, emoji: str, *, wait_for_message: bool = False) -> SendResult:
        """React to this message with an emoji (or empty string to remove)."""
        sender = self.sender_jid if self.chat_jid.endswith("@g.us") else None
        return await self._require_client().send_reaction(
            self.chat_jid,
            self.message_id,
            emoji,
            sender_jid=sender,
            wait_for_message=wait_for_message,
        )


__all__ = ["MessageEvent"]
