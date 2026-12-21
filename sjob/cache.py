"""Details cache (jobId -> phone/headcount/target/link state) and atomic file writes."""
import json
import os
import pathlib


def dumps(data) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def dumps_ordered(data) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def write_atomic(path, text: str) -> None:
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def load(path) -> dict[str, dict]:
    path = pathlib.Path(path)
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def save(path, data: dict[str, dict]) -> None:
    write_atomic(path, dumps(data))
