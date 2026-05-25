"""Dataclasses for pi RPC command responses."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Literal


@dataclass(frozen=True, slots=True, kw_only=True)
class RPCResponse:
    """A generic pi RPC command response."""

    command: str
    success: bool
    id: str | None = None
    data: dict | None = None
    error: str | None = None
    extra: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)
    type: Literal["response"] = field(default="response", init=False)

    @classmethod
    def from_dict(cls, payload: dict) -> RPCResponse:
        """Create an ``RPCResponse`` from a decoded JSON object."""
        return response_from_dict(payload)

    def to_json(self) -> str:
        """Return the original JSON payload for this response."""
        return json.dumps(self.raw)


def response_from_dict(payload: dict) -> RPCResponse:
    """Hydrate an RPC response dataclass from a decoded JSON object."""
    if payload.get("type") != "response":
        raise ValueError("RPC response payload must have type 'response'")

    command = payload.get("command")
    if not isinstance(command, str):
        raise ValueError("RPC response payload must include a string 'command' field")

    success = payload.get("success")
    if not isinstance(success, bool):
        raise ValueError("RPC response payload must include a boolean 'success' field")

    response_id = payload.get("id")
    if response_id is not None and not isinstance(response_id, str):
        response_id = None

    data = payload.get("data")
    if data is not None and not isinstance(data, dict):
        data = None

    error = payload.get("error")
    if error is not None and not isinstance(error, str):
        error = None

    known_fields = {"id", "type", "command", "success", "data", "error"}

    return RPCResponse(
        id=response_id,
        command=command,
        success=success,
        data=data,
        error=error,
        extra={name: value for name, value in payload.items() if name not in known_fields},
        raw=dict(payload),
    )
