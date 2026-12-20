# Receiving

Incoming stanzas are decrypted, turned into events and handed to the router. Handlers can
be sync or async; a failing handler is logged and does not stop the others.

## Events

```python
from aiowapy import (
    ChatStateEvent,
    ConnectedEvent,
    DisconnectedEvent,
    EditEvent,
    HistorySyncEvent,
    MessageEvent,
    NotificationEvent,
    PresenceEvent,
    ReactionEvent,
    ReceiptEvent,
    RevokeEvent,
)

@client.router.on(ReceiptEvent)
async def on_receipt(event: ReceiptEvent) -> None:
    print(event.receipt_type, event.message_ids)
```

| Event | When |
|---|---|
| `MessageEvent` | live incoming text/attachment (not emitted for history sync chunks) |
| `ReactionEvent` | emoji reaction, `text` empty when retracted |
| `EditEvent` | someone edited a message |
| `RevokeEvent` | someone deleted a message for everyone |
| `HistorySyncEvent` | a history sync chunk was downloaded and stored in SQLite |
| `ReceiptEvent` | delivery/read confirmation |
| `PresenceEvent` | user came online/offline, last seen |
| `ChatStateEvent` | typing/recording indicator |
| `ConnectedEvent` / `DisconnectedEvent` | connection lifecycle |
| `NotificationEvent` | server notifications not modeled yet (device changes, ...) |

## Filters

`aiowapy.router.F` builds small predicates; combine them with `&`, `|`, `~`:

```python
from aiowapy.router import F

@client.router.message(F.text.startswith("/start"))
async def start(event: MessageEvent) -> None: ...

@client.router.message(F.text.contains("invoice") & F.chat("1203630@g.us"))
async def invoice(event: MessageEvent) -> None: ...

@client.router.message(F.incoming & F.media("image"))
async def photo(event: MessageEvent) -> None: ...

@client.router.message(F.custom(lambda e: len(e.text or "") > 500))
async def long_text(event: MessageEvent) -> None: ...
```

Available: `F.text` (`.contains`, `.startswith`, `.endswith`, `.equals`), `F.chat`,
`F.sender`, `F.message_id`, `F.from_me`, `F.incoming`, `F.outgoing`,
`F.media(type)`, `F.custom(predicate)`.

## Offline routing

Try the [standalone offline example][offline-routing].

[offline-routing]: https://github.com/aiowapy/aiowapy/blob/main/examples/offline_routing.py

After installing dependencies with `uv sync`, from the repository root run:

```bash
uv run --offline --no-sync python examples/offline_routing.py
```

Expected output:

```text
on_ping: ping
'ping': 1 handler(s)
'hello': 0 handler(s)
```

`ping` invokes `on_ping` while `hello` matches no handler. The example uses synthetic
events and needs no connected client, credentials or session file.

The `uv` flags avoid dependency downloads and environment synchronization; they do
not provide OS-level network isolation.

## Reading a message

```python
@client.router.message(F.text)
async def handler(event: MessageEvent) -> None:
    print(event.chat_jid)      # where it came from
    print(event.sender_jid)    # who wrote it (group participant for groups)
    print(event.message_id)
    print(event.text)
    print(event.timestamp)     # unix seconds from the server
    print(event.media)         # MediaInfo or None
    print(event.from_me)
    print(event.raw)           # the original Node, if you need more
```

## Read and delivery receipts

Incoming messages are acknowledged automatically (`receipt type="delivery"`), which is
what makes your bot look online. Turn it off with `auto_receipts=False` and send your
own:

```python
await client.mark_read(event)                # receipt type="read"
await client.mark_read(event, receipt_type="delivery")
```

## Retry receipts

If decryption fails, the library asks the sender to resend (`receipt type="retry"`),
and from the second attempt it includes a fresh one-time prekey so the sender can start
a new session. Five attempts is the ceiling.

If *our* outgoing message fails on the other side, they send us a retry request; the
library drops the broken session and resends the stored payload from its outbox.

## Handler errors

`router.on_error` receives `(exception, event)`; without it the traceback is logged. One
broken handler never silences the rest.

## Removing a temporary handler

Keep a reference to the handler you register. When you no longer need it,
pass just that handler to `router.remove()`.

<!-- aiowapy:smoke-example temporary-handler -->

```python
async def temporary(event: MessageEvent) -> None:
    print(event.text)

client.router.on(MessageEvent)(temporary)
# ... later, e.g. after the expected reply arrived ...
client.router.remove(temporary)
```

`remove` returns `None`. If the only registrations on a router are two copies
of `temporary`, a single call removes both. A second call returns `None` and
removes nothing.

The router checks registrations across all event types and filters. It keeps
an entry if `registered_handler != handler` is true. A dispatch already in
progress uses the list of handlers it started with.

## History sync vs. live messages

Archived messages imported during history sync do **not** dispatch `MessageEvent`.
Instead, `Client._store_history` writes the chunk's chats and messages into the SQLite
session file and emits one `HistorySyncEvent` per chunk. Its `chats` and `messages`
fields are summary counters for that chunk (alongside `sync_type`, `chunk_order`, and
`has_more`), not individual message objects.

To inspect newly imported messages for a chat, handle `HistorySyncEvent` and read from
the local session store rather than treating imported rows like live traffic to auto-reply to:

```python
TARGET_CHAT = "49123456789@s.whatsapp.net"

@client.router.on(HistorySyncEvent)
async def on_history(event: HistorySyncEvent) -> None:
    print(f"chunk {event.chunk_order}: {event.chats} chats, {event.messages} messages")
    recent = await client.get_chat_history(TARGET_CHAT, limit=20)
    for message in recent:
        print(message.timestamp, message.message_id, message.text)
```

Do not send automated replies for imported history messages. See
[Storage and history](storage.md#history-sync) for the session schema and chunk table details.
