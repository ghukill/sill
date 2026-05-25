from sill.messages import AgentMessage, message_from_dict


def test_message_from_dict_preserves_known_and_unknown_fields() -> None:
    message = message_from_dict(
        {
            "role": "assistant",
            "content": [{"type": "text", "text": "Hello"}],
            "timestamp": 123,
            "provider": "example-provider",
            "responseId": "response-1",
            "providerSpecificField": {"kept": True},
        }
    )

    assert isinstance(message, AgentMessage)
    assert message.role == "assistant"
    assert message.is_assistant
    assert not message.is_user
    assert message.text == "Hello"
    assert message.timestamp == 123
    assert message.provider == "example-provider"
    assert message.responseId == "response-1"
    assert message.extra == {"providerSpecificField": {"kept": True}}
    assert message.raw["providerSpecificField"] == {"kept": True}


def test_message_text_supports_string_and_content_blocks() -> None:
    string_message = message_from_dict({"role": "user", "content": "Hello!"})
    block_message = message_from_dict(
        {
            "role": "assistant",
            "content": [
                {"type": "text", "text": "Hello"},
                {"type": "thinking", "thinking": "considering"},
                {"type": "text", "text": "!"},
            ],
        }
    )

    assert string_message.text == "Hello!"
    assert string_message.content_blocks == []
    assert block_message.text == "Hello!"
    assert block_message.thinking == "considering"


def test_message_tool_calls_are_exposed_as_content_blocks() -> None:
    message = message_from_dict(
        {
            "role": "assistant",
            "content": [
                {"type": "text", "text": "I'll run that."},
                {
                    "type": "toolCall",
                    "id": "call_123",
                    "name": "bash",
                    "arguments": {"command": "pwd"},
                },
            ],
        }
    )

    assert message.tool_calls == [
        {
            "type": "toolCall",
            "id": "call_123",
            "name": "bash",
            "arguments": {"command": "pwd"},
        }
    ]


def test_message_from_dict_requires_role() -> None:
    try:
        message_from_dict({"content": "missing role"})
    except ValueError as exc:
        assert "role" in str(exc)
    else:
        raise AssertionError("message_from_dict should require a role")
