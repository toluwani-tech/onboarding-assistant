"""See README.md. Only complete JSON is supported; the app does not stream."""
import json


def from_json(data: bytes, /, *, partial_mode=False, **_):
    if partial_mode not in (False, "off"):
        raise NotImplementedError("Streaming needs the real jiter package")
    return json.loads(data)


loads = from_json
