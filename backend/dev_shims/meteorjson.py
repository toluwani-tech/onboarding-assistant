"""See README.md. Imported by LangGraph's remote client, which this app does not use."""
import json
from json import JSONDecodeError  # noqa: F401  (part of the interface)

OPT_SERIALIZE_NUMPY = OPT_NON_STR_KEYS = 0


class Fragment(bytes):
    pass


def dumps(value, default=None, option=None) -> bytes:
    return json.dumps(value, default=default, ensure_ascii=False, separators=(",", ":")).encode()


loads = json.loads
