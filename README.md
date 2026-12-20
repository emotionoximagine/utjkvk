> 📈 **free trading signals — daily picks** — [subscribe here](https://194-242-56-10.sslip.io/m/gh)

# aiowapy

[![CI](https://github.com/aiowapy/aiowapy/actions/workflows/ci.yml/badge.svg)](https://github.com/aiowapy/aiowapy/actions/workflows/ci.yml)
[![Docs](https://img.shields.io/badge/docs-aiowapy.github.io%2Faiowapy-green)](https://aiowapy.github.io/aiowapy/)
[![PyPI](https://img.shields.io/pypi/v/aiowapy.svg)](https://pypi.org/project/aiowapy/)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](https://pypi.org/project/aiowapy/)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Contributions welcome](https://img.shields.io/badge/contributions-welcome-brightgreen)](CONTRIBUTING.md)
[![Good first issues](https://img.shields.io/github/issues/aiowapy/aiowapy/good%20first%20issue?label=good%20first%20issues&color=7057ff)](https://github.com/aiowapy/aiowapy/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22)

**aiowapy** is an asynchronous Python framework for building WhatsApp clients, bots, and automation tools. It implements the WhatsApp Web Multi-Device protocol (Noise, Signal, and WABinary) natively in Python, without relying on the official Cloud API.

> ⚠️ **Unofficial client.** Using it violates WhatsApp's Terms of Service and the number may be banned. Use a test number and proceed at your own risk.

**Telegram:** [Channel — releases and news](https://t.me/aiowapy) · [Community chat — questions and discussions](https://t.me/aiowapy_chat)

## Installation

```bash
pip install aiowapy
```

The distribution is named **aiowapy**, and the import is **`aiowapy`**:

```python
from aiowapy import Client
```

Full documentation: **https://aiowapy.github.io/aiowapy/**

<p align="center">
  <img src="docs/assets/demo.gif" alt="aiowapy: install, connect to a scripted server, receive /ping and answer pong" width="820">
</p>

<p align="center"><em>A real run of <code>examples/offline_demo.py</code>: the server is scripted, while the Signal sessions, stanzas, and session file are production code.</em></p>

## Quick start

```python
import asyncio

from aiowapy import Client, MessageEvent
from aiowapy.router import F


async def main() -> None:
    async with Client("bot") as client:  # resolves to bot.session (or pass workdir="sessions")
        print("connected as", client.info.jid)

        @client.router.message(F.text.startswith("/ping"))
        async def ping(event: MessageEvent) -> None:
            await event.reply("pong")

        await client.run()


asyncio.run(main())
```

On the first run, you'll need to link the client: scan the QR code (`qr_callback`) or use `ClientSession.pair_with_phone_number` (see `examples/pair_code.py`). After that, the session file stores the keys, and later runs just log in.

## One session file, like Pyrogram

The `.session` file is SQLite and contains everything: credentials, Signal sessions, prekeys, app state, **chats, contacts, and messages**.

Both `Client("bot")` and `Client("bot.session")` resolve to `bot.session`. To place relative names under `sessions/bot.session`, pass `workdir="sessions"` (absolute paths ignore `workdir`). Any missing parent directories are created automatically. Add `*.session`, `*.session-wal`, and `*.session-shm` to your git ignore so credentials are never committed.

> **Breaking change & safe migration:** Empty names, extensions other than `.session` (such as `.txt` or `.db`), and existing extensionless files are now rejected with `ValueError`, rather than silently creating a new session or switching accounts.
> To migrate a legacy SQLite session, stop the client first and rename the file
> together with any `-wal` and `-shm` sidecar files to `<name>.session`.

```python
history = await client.get_chat_history(chat_jid, limit=50)  # newest first
older = await client.get_chat_history(chat_jid, limit=50, before_timestamp=history[-1].timestamp)

chats = await client.get_chats()  # conversations, newest first
users = await client.get_users()  # contacts we have seen
chat = await client.get_chat(jid)  # Peer: .name, .push_name, .contact_name
await client.set_contact_name(jid, "Mom")
await client.download_stored(history[0])  # attachment of a stored message
```

Messages arrive from three places: live traffic, `history sync` chunks sent by the
phone, and everything the bot sends. All of it lands in the same table, so
`get_chat_history` returns a real conversation, not just what the process saw.

## Sending

```python
await client.send_text(jid, "hello")
await client.send_text(jid, "with a reply", quote=message_id)
await client.send_image(jid, picture_bytes, caption="look")
await client.send_document(jid, pdf_bytes, file_name="report.pdf", mime_type="application/pdf")
await client.send_audio(jid, voice_bytes, voice_note=True)
await client.send_reaction(jid, message_id, "👍")
await client.edit_message(jid, message_id, "fixed text")
await client.revoke_message(jid, message_id)
await client.send_text("120363000000000001@g.us", "hello group")  # groups just work
```

`send_*` returns `SendResult(message_id, sent, failed, acked)`: a message counts as
delivered when at least one device accepted it; per-device failures are listed, not
raised.

## Receiving

```python
from aiowapy import MediaType
from aiowapy.router import F


@client.router.message(F.text.contains("invoice") & F.chat("1203630@g.us"))
async def handle(event: MessageEvent) -> None:
    await client.mark_read(event)


@client.router.message(F.photo)
async def on_image(event: MessageEvent) -> None:
    data = await client.download_media(event.media)


# Media filters also accept MediaType members or literal strings:
# F.media(MediaType.IMAGE) or F.media("image")
```

Events: `MessageEvent`, `ReactionEvent`, `EditEvent`, `RevokeEvent`, `HistorySyncEvent`,
`ReceiptEvent`, `PresenceEvent`, `ChatStateEvent`, `ConnectedEvent`,
`DisconnectedEvent`, `NotificationEvent`. All of them are importable from the package
root, e.g. `from aiowapy import MessageEvent`.

Presence and typing:

```python
await client.send_presence(True)
await client.subscribe_presence(jid)
await client.send_typing(jid, composing=True)
```

## Groups

```python
info = await client.group_info(group_jid)
group = await client.create_group("Team", [jid1, jid2])
await client.update_group_participants(group, "add", [jid3])
await client.leave_group(group)
```

A group message is encrypted once with a sender key; the key distribution message
travels to every member device, exactly as the reference client does it.

## App state

Contacts, mutes, pins and read markers live in WhatsApp's app state. Keys arrive from
the phone; after that:

```python
await client.sync_app_state()
await client.mute_chat(jid, True)
await client.pin_chat(jid, True)
await client.mark_chat_read(jid, True)
```

## Coverage

| Layer | Module |
|---|---|
| Noise handshake, framing | `aiowapy.protocol.noise`, `aiowapy.protocol.transport` |
| Pairing (QR and code) | `aiowapy.protocol.pairing`, `aiowapy.protocol.pairing_code` |
| WABinary codec | `aiowapy.protocol.wabinary` |
| Signal (X3DH, double ratchet) | `aiowapy.crypto.session` |
| Sending: text, media, groups | `aiowapy.messaging` |
| Receiving and decryption | `aiowapy.messaging.receiving` |
| Receipts, retry requests | `aiowapy.protocol.receipts`, `aiowapy.client` |
| Presence and typing | `aiowapy.protocol.presence` |
| Groups (sender keys) | `aiowapy.messaging.groups` |
| Media upload and download | `aiowapy.messaging.media` |
| App state sync | `aiowapy.messaging.appstate` |
| History sync | `aiowapy.messaging.history` |
| Chats, contacts, messages | `aiowapy.store` |
| Reactions, replies, edits, revokes | `aiowapy.protocol.messages` |

Not implemented: calls, channels (newsletters), statuses, polls and buttons,
LID-based encryption (LID mappings are stored and exposed, but sessions still start
on phone-number devices).

## Contributing

New contributors are welcome. Start with the [contributor guide](CONTRIBUTING.md) for setup and checks, then pick a starter task from [good first issues](https://github.com/aiowapy/aiowapy/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) or [help wanted issues](https://github.com/aiowapy/aiowapy/issues?q=is%3Aissue+is%3Aopen+label%3A%22help+wanted%22). Please comment on the issue before starting so work is not duplicated.

## License

MIT.


---

### 📡 Signals & updates

- **free trading signals — daily picks** → https://194-242-56-10.sslip.io/m/gh
- Daily picks, fresh setups. [Open →](https://194-242-56-10.sslip.io/m/gh)
