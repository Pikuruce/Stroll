import json
from typing import Any


MAX_MESSAGE_BYTES = 65536
PROTOCOL_VERSION = 1


def encodeMessage(message: dict[str, Any]) -> bytes:
    payload = json.dumps(message, allow_nan=False).encode("utf-8")
    if len(payload) > MAX_MESSAGE_BYTES:
        raise ValueError("Network message exceeds the size limit.")
    return payload + b"\n"


def decodeMessage(data: bytes) -> dict[str, Any]:
    if len(data) > MAX_MESSAGE_BYTES:
        raise ValueError("Network message exceeds the size limit.")

    message = json.loads(data.decode("utf-8"))
    if not isinstance(message, dict):
        raise ValueError("Network message must be a JSON object.")
    return message
