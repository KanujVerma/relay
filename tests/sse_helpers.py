"""Shared offline SSE and monotonic-clock helpers for unit tests."""
from __future__ import annotations

import json


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class FakeHTTPResponse:
    def __init__(self, lines):
        self.lines = iter(lines)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def readline(self):
        return next(self.lines, b"")


def event_lines(kind, payload):
    return [
        ("event: " + kind + "\n").encode(),
        ("data: " + json.dumps(payload) + "\n").encode(),
        b"\n",
    ]


def sequenced_events(answer, *, complete=True):
    result = event_lines("response.output_text.delta", {
        "type": "response.output_text.delta",
        "sequence_number": 1, "delta": answer,
    })
    if complete:
        result += event_lines("response.completed", {
            "type": "response.completed", "sequence_number": 2,
            "response": {"status": "completed"},
        })
    return result
