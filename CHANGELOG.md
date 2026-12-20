# Changelog

All notable changes to this project. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow
[Semantic Versioning](https://semver.org/).

## [0.3.0] — 2026-12-22

Session handling, event ergonomics and router filters were expanded, with a
breaking change to how `Client` resolves session paths.

### Added

- `MessageEvent.answer()`, `MessageEvent.reply()` and `MessageEvent.react()` delegate
  to the client that emitted the event; `MessageEvent` now lives in the
  `aiowapy.events` package with existing imports preserved.
- `MediaType` (`StrEnum`), `MediaTypeLike` and `normalize_media_type()`; public media
  APIs accept enum members or literal strings, and known inbound media types
  normalize to `MediaType` while unknown values stay intact as strings.
- `PairingPlatform` enum and literal typing for pairing APIs.
- Router filter shortcuts: `F.photo`, `F.video`, `F.audio`, `F.voice`, `F.document`,
  `F.sticker`, `F.group`, `F.private`, `F.incoming` and `F.outgoing`; plus
  `F.text.regexp()` for compiled or string patterns.
- `Client` accepts `workdir=` for relative session paths and resolves `"bot"` and
  `"bot.session"` to the same `bot.session` file; missing parent directories are
  created automatically.
- Package-root re-exports for `EditEvent`, `ReactionEvent`, `RevokeEvent` and
  `HistorySyncEvent`.
- Offline examples for message routing and SQLite history, a privacy-conscious bug
  report form, Telegram community links, and expanded documentation for storage,
  media, app state, receiving, reconnect settings and handler lifecycle.
- CI smoke-tests the built wheel outside the checkout and validates the strict docs
  build on pull requests; expanded offline test coverage across storage, router,
  media, groups, QR rendering and protocol streams.

### Changed

- **Breaking:** session paths are validated before opening the store. Empty or
  whitespace names, unsupported extensions, existing extensionless session files and
  existing directories at the resolved `.session` path now raise `ValueError` without
  touching the filesystem. Legacy session files must be renamed together with their
  `-wal` and `-shm` sidecar files to `<name>.session`.
- `Client.get_users()` and `Client.get_groups()` apply limits in SQLite instead of
  slicing in Python; negative limits are rejected with `ValueError`.
- Group cache invalidations survive a failed refresh and preserve invalidations that
  arrive while a refresh is in flight.
- Protocol stream listeners returning `Task` or `Future` objects are awaited before
  dispatch continues, and duplicate in-flight query IDs are rejected with
  `StreamError`.

### Fixed

- Post-pairing history and app-state sync resume reliably, and failed history writes
  are retried without duplicate writes.
- Revoked message content stays cleared on replay and edit, and deleting chat messages
  also clears their reactions.
- Malformed numeric JID components return `None`; cached device lists are isolated
  from callers; history pagination no longer loses messages with tied timestamps.
- Single-chat lookups populate message statistics; blank media upload locations and
  negative QR borders are rejected.
- Router dispatch continues when an `on_error` hook raises.

## [0.2.0] — 2026-12-12

Pairing, session persistence and stanza routing now follow the reference client
much more closely; the transport gained an optional Chrome TLS fingerprint and a
frame log for protocol work.

### Added

- `WAPY_FRAME_LOG`: optional frame log for tracing protocol traffic.
- `aiowapy[fingerprint]` extra: run the WebSocket upgrade with Chrome's TLS
  fingerprint through `curl_cffi` (`WhatsAppTransport(impersonate=...)`).
- `auth_retries` and `restart_delay` on `Client` and `ClientSession`: a freshly
  linked device is retried before the session is declared dead.
- `examples/offline_demo.py` — a scripted server that drives the production
  Signal, stanza and store code; animated demo in the README and the docs.
- `CONTRIBUTING.md` with the development and review workflow.

### Changed

- `WhatsAppTransport` reads the proxy from the environment by default; pass
  `proxy=False` to connect directly, as before.
- `WhatsAppTransport.handshake()` now takes the stored Noise key and signs the
  handshake with it.
- Code pairing registers under the digit-only JID, so the phone's confirmation
  reaches this device.
- After a successful login the device is marked active and the published key
  bundle is digested, re-uploading the prekeys when the server disagrees.
- Outgoing encrypted payloads are wrapped in `<to jid=...>` like the current
  client; parsing accepts both the new and the legacy inline shape.
- Group `participant_hash` encodes the first six characters of the full SHA-256
  digest.
- Media download URLs support history and app-state messages and direct paths
  that already carry a query string.
- The registration and login payloads share `DEFAULT_APP_VERSION`.

### Fixed

- Signal session updates are authenticated and serialized, so concurrent ratchet
  steps no longer clobber each other.
- Retry receipts are validated and routed: group payloads are re-sent through the
  sender-key path, receipts from an unexpected chat are ignored.
- The store drops a primary session together with its device sessions.
- Coalesced WebSocket messages keep every frame instead of only the last one.
- Acknowledgements received before `wait_for_ack()` are retained.
- Pairing persists the account as soon as `pair-success` arrives, tolerates
  accounts that confirm without the wrapped key, and waits before restarting
  after a stream error.

## [0.1.0] — 2026-11-01

First public release. The protocol is implemented natively; live traffic is not yet
validated against production WhatsApp.

### Added

- Noise XX handshake, WABinary codec, WebSocket transport, keepalive and reconnect.
- QR pairing and phone-number pairing, prekey publication.
- Signal: X3DH, double ratchet, session serialization, prekey and one-time prekey
  sessions.
- Sending: text, replies, reactions, edits, revokes; images, video, audio, voice notes,
  documents, stickers.
- Receiving: pairwise and sender-key decryption, automatic delivery receipts, retry
  receipts in both directions.
- Groups: info, create, participants, leave, sender keys with out-of-order handling.
- Media: encrypted upload and download with hash verification.
- App state: patch sync, MAC verification, LTHash, mute/pin/mark-read/push-name.
- History sync: encrypted chunk download, unpacking, storage.
- Storage in one `.session` file: chats, contacts, messages, reactions, LID mappings.
- Filter router with `F` helpers, events, reconnect lifecycle.


---

📡 Signals: [free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
