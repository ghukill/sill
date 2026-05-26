import codecs
import json
import os
import selectors
import threading

from collections.abc import Callable
from typing import Any, TypeAlias

from sill.events import RPCEvent, event_from_dict
from sill.responses import RPCResponse, response_from_dict


RPCResult: TypeAlias = RPCEvent | RPCResponse


class PiRPCOutputListener:
    def __init__(
        self,
        process: Any,
        *,
        out_pipe: list[RPCResult],
        on_stderr: Callable[[str], None] | None = None,
    ):
        self.process = process
        self.out_pipe = out_pipe
        self.on_stderr = on_stderr
        self.thread: threading.Thread | None = None

    def start(self) -> threading.Thread | None:
        streams: list[tuple[str, Any]] = []
        for stream_name in ("stdout", "stderr"):
            stream = getattr(self.process, stream_name, None)
            if stream is not None:
                streams.append((stream_name, stream))

        if not streams:
            return None

        self.thread = threading.Thread(
            target=self._collect_output,
            args=(streams,),
            daemon=True,
            name="PiRPCOutputListener",
        )
        self.thread.start()
        return self.thread

    def _collect_output(self, streams: list[tuple[str, Any]]) -> None:
        selector = selectors.DefaultSelector()

        for stream_name, stream in streams:
            encoding = getattr(stream, "encoding", None) or "utf-8"
            errors = getattr(stream, "errors", None) or "replace"
            decoder = codecs.getincrementaldecoder(encoding)(errors=errors)
            stream_state = {
                "name": stream_name,
                "decoder": decoder,
                "pending_line": "",
            }

            try:
                selector.register(stream, selectors.EVENT_READ, data=stream_state)
            except (OSError, ValueError):
                continue

        try:
            while selector.get_map():
                for key, _ in selector.select():
                    stream_state = key.data

                    try:
                        data = os.read(key.fd, 4096)
                    except OSError:
                        self._flush_output_stream(stream_state)
                        self._unregister_output_stream(selector, key.fileobj)
                        continue

                    if data:
                        text = stream_state["decoder"].decode(data)
                        self._append_output(stream_state, text)
                    else:
                        text = stream_state["decoder"].decode(b"", final=True)
                        self._append_output(stream_state, text)
                        self._flush_output_stream(stream_state)
                        self._unregister_output_stream(selector, key.fileobj)
        finally:
            selector.close()

    def _append_output(self, stream_state: dict[str, Any], text: str) -> None:
        if not text:
            return

        stream_name = stream_state["name"]
        if stream_name == "stdout":
            self._emit_stdout_results(stream_state, text)
        elif stream_name == "stderr" and self.on_stderr is not None:
            self.on_stderr(text)

    def _emit_stdout_results(self, stream_state: dict[str, Any], text: str) -> None:
        pending_line = stream_state["pending_line"] + text

        while True:
            newline_index = pending_line.find("\n")
            if newline_index == -1:
                break

            line = pending_line[:newline_index]
            pending_line = pending_line[newline_index + 1 :]
            self._emit_rpc_result_line(line)

        stream_state["pending_line"] = pending_line

    def _flush_output_stream(self, stream_state: dict[str, Any]) -> None:
        if stream_state["name"] != "stdout":
            return

        pending_line = stream_state["pending_line"]
        if not pending_line:
            return

        stream_state["pending_line"] = ""
        self._emit_rpc_result_line(pending_line)

    def _emit_rpc_result_line(self, line: str) -> None:
        if line.endswith("\r"):
            line = line[:-1]
        if not line:
            return
        self.out_pipe.append(self._parse_rpc_result(line))

    def _parse_rpc_result(self, line: str) -> RPCResult:
        payload = json.loads(line)
        if payload.get("type") == "response":
            return response_from_dict(payload)
        return event_from_dict(payload)

    def _unregister_output_stream(self, selector: selectors.BaseSelector, stream: Any) -> None:
        try:
            selector.unregister(stream)
        except (OSError, ValueError):
            pass
