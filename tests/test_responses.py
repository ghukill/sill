import json

import pytest

from sill.responses import RPCResponse, response_from_dict


def test_response_from_dict_hydrates_generic_response() -> None:
    payload = {
        "id": "req-1",
        "type": "response",
        "command": "get_messages",
        "success": True,
        "data": {"messages": []},
        "futureField": "kept",
    }

    response = response_from_dict(payload)

    assert isinstance(response, RPCResponse)
    assert response.type == "response"
    assert response.id == "req-1"
    assert response.command == "get_messages"
    assert response.success is True
    assert response.data == {"messages": []}
    assert response.extra == {"futureField": "kept"}
    assert response.raw == payload
    assert json.loads(response.to_json()) == payload


def test_response_from_dict_hydrates_error_response() -> None:
    response = response_from_dict(
        {
            "type": "response",
            "command": "set_model",
            "success": False,
            "error": "Model not found",
        }
    )

    assert response.success is False
    assert response.error == "Model not found"


def test_response_from_dict_requires_response_type_command_and_success() -> None:
    with pytest.raises(ValueError, match="type"):
        response_from_dict({"type": "agent_start"})

    with pytest.raises(ValueError, match="command"):
        response_from_dict({"type": "response", "success": True})

    with pytest.raises(ValueError, match="success"):
        response_from_dict({"type": "response", "command": "get_state"})
