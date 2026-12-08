"""The server acknowledges heartbeats so a Connector can detect a dead path."""

import asyncio
from types import SimpleNamespace

from agent_server.api.connector_ingress import _acknowledge_heartbeat


class FakeWebSocket:
    def __init__(self, error: Exception | None = None) -> None:
        self.sent: list[dict] = []
        self.error = error

    async def send_json(self, payload: dict) -> None:
        if self.error is not None:
            raise self.error
        self.sent.append(payload)


def test_acknowledgement_has_a_stable_shape():
    websocket = FakeWebSocket()

    asyncio.run(_acknowledge_heartbeat(websocket, SimpleNamespace(send_lock=asyncio.Lock())))

    assert websocket.sent == [
        {
            "type": "notification",
            "method": "connector.heartbeat.ack",
            "params": {},
        }
    ]


def test_a_failed_acknowledgement_never_breaks_the_reader():
    websocket = FakeWebSocket(OSError("connection lost"))

    asyncio.run(_acknowledge_heartbeat(websocket, SimpleNamespace(send_lock=asyncio.Lock())))

    assert websocket.sent == []
