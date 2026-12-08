"""The heartbeat acknowledgement lets the Connector notice a dead path."""

import asyncio
import json
import time
from types import SimpleNamespace

import pytest

from connector.server.client import (
    HEARTBEAT_ACK_TIMEOUT_SECONDS,
    BackendRpcClient,
)
from connector.server.errors import ConnectorNetworkError


def client_with(heartbeat_seconds: float) -> BackendRpcClient:
    client = object.__new__(BackendRpcClient)
    client.config = SimpleNamespace(heartbeat_seconds=heartbeat_seconds)
    client._heartbeat_ack_at = None
    return client


def test_the_loop_reconnects_once_acknowledgements_stop():
    client = client_with(0.01)
    sent = []

    async def send_notification(method, params):
        sent.append(method)
        # The first ack is old enough to have missed its deadline.
        client._heartbeat_ack_at = time.monotonic() - HEARTBEAT_ACK_TIMEOUT_SECONDS - 1

    client.send_notification = send_notification

    with pytest.raises(ConnectorNetworkError):
        asyncio.run(asyncio.wait_for(client._heartbeat_loop(), 2))

    assert sent == ["connector.heartbeat"]


def test_a_server_without_acks_keeps_the_old_behavior():
    client = client_with(0.01)
    sent = []

    async def send_notification(method, params):
        sent.append(method)

    client.send_notification = send_notification

    async def run():
        # No ack ever arrives: the check stays off instead of reconnecting.
        await asyncio.wait_for(client._heartbeat_loop(), 0.05)

    with pytest.raises(asyncio.TimeoutError):
        asyncio.run(run())
    assert len(sent) >= 2


def test_recent_acknowledgements_keep_the_loop_running():
    client = client_with(0.01)
    sent = []

    async def send_notification(method, params):
        sent.append(method)
        client._heartbeat_ack_at = time.monotonic()

    client.send_notification = send_notification

    async def run():
        await asyncio.wait_for(client._heartbeat_loop(), 0.05)

    with pytest.raises(asyncio.TimeoutError):
        asyncio.run(run())
    assert len(sent) >= 2


def test_backend_acknowledgements_are_consumed_instead_of_dispatched():
    client = object.__new__(BackendRpcClient)
    client._heartbeat_ack_at = None
    dispatched = []
    client.start_message = lambda message, request_session=None: dispatched.append(
        message
    )

    async def messages():
        yield json.dumps(
            {"type": "notification", "method": "connector.heartbeat.ack", "params": {}}
        )
        yield json.dumps({"type": "request", "id": "1", "method": "x", "params": {}})

    asyncio.run(client._read_backend_messages(messages(), None))

    assert client._heartbeat_ack_at is not None
    assert dispatched == [{"type": "request", "id": "1", "method": "x", "params": {}}]
