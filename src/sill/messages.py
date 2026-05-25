"""Flexible wrappers for pi RPC message payloads."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TypeAlias


MessageContent: TypeAlias = str | list[dict] | None


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentMessage:
    """A lightly-typed pi agent message.

    The RPC protocol may add provider-specific or pi-specific fields over time. Known
    top-level fields are exposed directly, while unknown fields are preserved in
    ``extra`` and the original payload is preserved in ``raw``.
    """

    role: str
    content: MessageContent = None
    timestamp: int | None = None

    # Assistant message metadata.
    api: str | None = None
    provider: str | None = None
    model: str | None = None
    usage: dict | None = None
    stopReason: str | None = None
    responseId: str | None = None

    # Tool result message metadata.
    toolCallId: str | None = None
    toolName: str | None = None
    isError: bool | None = None

    # Bash execution message metadata.
    command: str | None = None
    output: str | None = None
    exitCode: int | None = None
    cancelled: bool | None = None
    truncated: bool | None = None
    fullOutputPath: str | None = None

    # User message metadata.
    attachments: list[dict] = field(default_factory=list)

    extra: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, payload: dict) -> AgentMessage:
        """Create an ``AgentMessage`` from a decoded JSON object."""
        return message_from_dict(payload)

    @property
    def is_user(self) -> bool:
        return self.role == "user"

    @property
    def is_assistant(self) -> bool:
        return self.role == "assistant"

    @property
    def is_tool_result(self) -> bool:
        return self.role == "toolResult"

    @property
    def is_bash_execution(self) -> bool:
        return self.role == "bashExecution"

    @property
    def content_blocks(self) -> list[dict]:
        """Return list-style content blocks, ignoring string content."""
        if isinstance(self.content, list):
            return [block for block in self.content if isinstance(block, dict)]
        return []

    @property
    def text(self) -> str:
        """Return concatenated text content where it is easy to identify."""
        if isinstance(self.content, str):
            return self.content

        chunks: list[str] = []
        for block in self.content_blocks:
            text = block.get("text")
            if isinstance(text, str):
                chunks.append(text)
        return "".join(chunks)

    @property
    def thinking(self) -> str:
        """Return concatenated thinking content where present."""
        chunks: list[str] = []
        for block in self.content_blocks:
            thinking = block.get("thinking")
            if isinstance(thinking, str):
                chunks.append(thinking)
        return "".join(chunks)

    @property
    def tool_calls(self) -> list[dict]:
        """Return content blocks that look like tool calls."""
        return [
            block
            for block in self.content_blocks
            if block.get("type") == "toolCall"
        ]


def _optional_str(value: object) -> str | None:
    if isinstance(value, str):
        return value
    return None


def _optional_int(value: object) -> int | None:
    if isinstance(value, int):
        return value
    return None


def _optional_bool(value: object) -> bool | None:
    if isinstance(value, bool):
        return value
    return None


def _optional_dict(value: object) -> dict | None:
    if isinstance(value, dict):
        return value
    return None


def _dict_list(value: object) -> list[dict]:
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    return []


def _message_content(value: object) -> MessageContent:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return _dict_list(value)
    return None


def message_from_dict(payload: dict) -> AgentMessage:
    """Hydrate a lightly-typed message wrapper from a decoded JSON object."""
    role = payload.get("role")
    if not isinstance(role, str):
        raise ValueError("Agent message payload must include a string 'role' field")

    known_fields = {
        "role",
        "content",
        "timestamp",
        "api",
        "provider",
        "model",
        "usage",
        "stopReason",
        "responseId",
        "toolCallId",
        "toolName",
        "isError",
        "command",
        "output",
        "exitCode",
        "cancelled",
        "truncated",
        "fullOutputPath",
        "attachments",
    }

    return AgentMessage(
        role=role,
        content=_message_content(payload.get("content")),
        timestamp=_optional_int(payload.get("timestamp")),
        api=_optional_str(payload.get("api")),
        provider=_optional_str(payload.get("provider")),
        model=_optional_str(payload.get("model")),
        usage=_optional_dict(payload.get("usage")),
        stopReason=_optional_str(payload.get("stopReason")),
        responseId=_optional_str(payload.get("responseId")),
        toolCallId=_optional_str(payload.get("toolCallId")),
        toolName=_optional_str(payload.get("toolName")),
        isError=_optional_bool(payload.get("isError")),
        command=_optional_str(payload.get("command")),
        output=_optional_str(payload.get("output")),
        exitCode=_optional_int(payload.get("exitCode")),
        cancelled=_optional_bool(payload.get("cancelled")),
        truncated=_optional_bool(payload.get("truncated")),
        fullOutputPath=_optional_str(payload.get("fullOutputPath")),
        attachments=_dict_list(payload.get("attachments")),
        extra={
            name: value for name, value in payload.items() if name not in known_fields
        },
        raw=dict(payload),
    )
