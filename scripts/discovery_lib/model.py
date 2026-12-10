"""The only module that serialises canonical discovery artifacts."""
from __future__ import annotations
import json
from pathlib import Path


def load(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"missing discovery artifact: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"malformed JSON in {path}: {exc}") from exc


def save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=2, ensure_ascii=False, sort_keys=False)
    path.write_text(text + "\n", encoding="utf-8")


def empty_tree(run: str) -> dict:
    return {
        "run": run,
        "outcome": {
            "id": "OUT-1",
            "statement": "",
            "metric": "",
            "baseline": "unknown",
            "target": None,
        },
        "opportunities": [],
        "solutions": [],
        "assumptions": [],
    }


def empty_ledger() -> dict:
    return {"records": [], "inference": []}
