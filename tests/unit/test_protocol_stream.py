# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import asyncio

import pytest

from aiowapy.protocol.stream import MAX_EARLY_ACKS, NodeStream, StreamError, child, children
from aiowapy.protocol.transport import TransportError
from aiowapy.protocol.wabinary import Node, decode_node, encode_node


class FakeTransport:
    """In-memory transport: records sent frames and replays queued ones."""

    def __init__(self) -> None:
        self.sent: list[bytes] = []
        self.incoming: asyncio.Queue[bytes] = asyncio.Queue()

    async def send_encrypted(self, payload: bytes) -> None:
        self.sent.append(payload)

    async def recv_encrypted(self) -> bytes:
        return await self.incoming.get()


def test_child_helpers() -> None:
    node = Node(tag="iq", content=[Node(tag="pair-device"), Node(tag="other")])
    assert child(node, "pair-device") is not None
    assert child(node, "missing") is None
    assert len(children(node, "other")) == 1
    assert child(Node(tag="iq", content=b"bytes"), "x") is None


async def test_send_encodes_the_node() -> None:
    transport = FakeTransport()
    stream = NodeStream(transport)  # type: ignore[arg-type]
    node = Node(tag="presence", attrs={"type": "available"})
    await stream.send(node)
    assert decode_node(transport.sent[0]) == node


async def test_query_resolves_on_matching_id() -> None:
    transport = FakeTransport()
    stream = NodeStream(transport)  # type: ignore[arg-type]
    await stream.start()

    async def reply() -> None:
        await asyncio.sleep(0.05)
        await transport.incoming.put(
            encode_node(Node(tag="iq", attrs={"id": "42", "type": "result"}))
        )

    task = asyncio.create_task(reply())
    response = await stream.query(Node(tag="iq", attrs={"id": "42", "type": "get"}))
    assert response.attrs["type"] == "result"
    await task
    await stream.close()


async def test_query_requires_an_id() -> None:
    stream = NodeStream(FakeTransport())  # type: ignore[arg-type]
    with pytest.raises(StreamError):
        await stream.query(Node(tag="iq", attrs={"type": "get"}))


async def test_query_times_out() -> None:
    stream = NodeStream(FakeTransport())  # type: ignore[arg-type]
    with pytest.raises(StreamError):
        await stream.query(Node(tag="iq", attrs={"id": "1"}), timeout=0.05)


async def test_duplicate_in_flight_query_id_is_rejected() -> None:
    class SignallingTransport(FakeTransport):
        def __init__(self) -> None:
            super().__init__()
            self.first_send = asyncio.Event()

        async def send_encrypted(self, payload: bytes) -> None:
            await super().send_encrypted(payload)
            self.first_send.set()

    transport = SignallingTransport()
    stream = NodeStream(transport)  # type: ignore[arg-type]
    await stream.start()
    original = asyncio.create_task(
        stream.query(Node(tag="iq", attrs={"id": "42", "type": "get"}), timeout=5)
    )
    await transport.first_send.wait()

    with pytest.raises(StreamError, match="already in flight"):
        await stream.query(Node(tag="iq", attrs={"id": "42", "type": "get"}), timeout=0.2)
    assert len(transport.sent) == 1

    await transport.incoming.put(encode_node(Node(tag="iq", attrs={"id": "42", "type": "result"})))
    response = await original
    assert response.attrs["type"] == "result"

    reuse = asyncio.create_task(
        stream.query(Node(tag="iq", attrs={"id": "42", "type": "get"}), timeout=5)
    )
    await asyncio.sleep(0.01)
    assert len(transport.sent) == 2
    await transport.incoming.put(encode_node(Node(tag="iq", attrs={"id": "42", "type": "result"})))
    assert (await reuse).attrs["type"] == "result"
    await stream.close()


async def test_close_and_reader_exit_release_pending_waits() -> None:
    # Explicit close: long deadlines, so only the shutdown can end these waits.
    transport = FakeTransport()
    stream = NodeStream(transport)  # type: ignore[arg-type]
    await stream.start()
    query_task = asyncio.create_task(
        stream.query(Node(tag="iq", attrs={"id": "q1", "type": "get"}), timeout=30)
    )
    ack_task = asyncio.create_task(stream.wait_for_ack("m1", timeout=30))
    await asyncio.sleep(0.01)
    await stream.close()
    await stream.close()  # repeated close must be harmless
    _, pending = await asyncio.wait({query_task, ack_task}, timeout=0.5)
    assert not pending, "still pending after close"
    with pytest.raises(StreamError):
        await query_task
    assert await ack_task is False

    # Reader exit: the transport fails only after both waits are registered.
    gate = asyncio.Event()

    class FailingTransport(FakeTransport):
        async def recv_encrypted(self) -> bytes:
            await gate.wait()
            raise TransportError("socket is closed")

    reader_stream = NodeStream(FailingTransport())  # type: ignore[arg-type]
    await reader_stream.start()
    query_task = asyncio.create_task(
        reader_stream.query(Node(tag="iq", attrs={"id": "q2", "type": "get"}), timeout=30)
    )
    ack_task = asyncio.create_task(reader_stream.wait_for_ack("m2", timeout=30))
    await asyncio.sleep(0.01)
    gate.set()
    _, pending = await asyncio.wait({query_task, ack_task}, timeout=0.5)
    assert not pending, "still pending after reader exit"
    with pytest.raises(StreamError):
        await query_task
    assert await ack_task is False
    await reader_stream.close()


async def test_listeners_see_non_query_nodes() -> None:
    transport = FakeTransport()
    stream = NodeStream(transport)  # type: ignore[arg-type]
    seen: list[str] = []

    def listener(node: Node) -> None:
        seen.append(node.tag)

    stream.on_node(listener)
    await stream.start()
    await transport.incoming.put(encode_node(Node(tag="success", attrs={"lid": "1"})))
    for _ in range(50):
        if seen:
            break
        await asyncio.sleep(0.01)
    assert seen == ["success"]
    await stream.close()


async def test_listener_returning_task_is_awaited_before_next_listener() -> None:
    stream = NodeStream(FakeTransport())  # type: ignore[arg-type]
    loop = asyncio.get_running_loop()
    gate: asyncio.Future[None] = loop.create_future()
    order: list[str] = []

    async def finish_later() -> None:
        await gate
        order.append("task")

    def task_listener(node: Node) -> asyncio.Task[None]:
        return loop.create_task(finish_later())

    def second_listener(node: Node) -> None:
        order.append("second")

    stream.on_node(task_listener)
    stream.on_node(second_listener)
    gate.set_result(None)
    await stream._dispatch(Node(tag="success"))
    assert order == ["task", "second"]


async def test_listener_returning_future_is_awaited_before_next_listener() -> None:
    stream = NodeStream(FakeTransport())  # type: ignore[arg-type]
    loop = asyncio.get_running_loop()
    future: asyncio.Future[None] = loop.create_future()
    seen: list[bool] = []

    def future_listener(node: Node) -> asyncio.Future[None]:
        loop.call_soon(future.set_result, None)
        return future

    def second_listener(node: Node) -> None:
        seen.append(future.done())

    stream.on_node(future_listener)
    stream.on_node(second_listener)
    await stream._dispatch(Node(tag="success"))
    assert seen == [True]


async def test_send_failure_is_wrapped() -> None:
    class Broken(FakeTransport):
        async def send_encrypted(self, payload: bytes) -> None:
            raise TransportError("socket is closed")

    stream = NodeStream(Broken())  # type: ignore[arg-type]
    with pytest.raises(StreamError):
        await stream.send(Node(tag="iq"))


async def test_ack_received_during_send_is_retained() -> None:
    class ImmediateAck(FakeTransport):
        async def send_encrypted(self, payload: bytes) -> None:
            node = decode_node(payload)
            await stream._dispatch(Node(tag="ack", attrs={"id": node.attrs["id"]}))

    stream = NodeStream(ImmediateAck())
    await stream.send(Node(tag="message", attrs={"id": "early"}))
    assert await stream.wait_for_ack("early", timeout=0.01)
    assert not await stream.wait_for_ack("other", timeout=0.01)
    assert not await stream.wait_for_ack("early", timeout=0.01)


async def test_ack_received_while_waiting() -> None:
    stream = NodeStream(FakeTransport())
    waiter = asyncio.create_task(stream.wait_for_ack("waiting", timeout=1))
    await asyncio.sleep(0)
    await stream._dispatch(Node(tag="ack", attrs={"id": "waiting"}))
    assert await waiter


async def test_unclaimed_ack_cache_is_bounded() -> None:
    stream = NodeStream(FakeTransport())
    for index in range(MAX_EARLY_ACKS + 1):
        await stream._dispatch(Node(tag="ack", attrs={"id": str(index)}))
    assert not await stream.wait_for_ack("0", timeout=0.01)
    assert await stream.wait_for_ack(str(MAX_EARLY_ACKS), timeout=0.01)
