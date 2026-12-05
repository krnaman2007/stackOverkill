"""Rebuilds stock levels from the warehouse event feed."""

import json
from datetime import datetime


def load_events(path) -> list:
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _sort_key(event):
    timestamp = event["at"]
    if timestamp.endswith("Z"):
        timestamp = timestamp[:-1] + "+00:00"

    return (datetime.fromisoformat(timestamp), event["source"], event["seq"])


def replay(events) -> dict:
    """Return {sku: {"on_hand": int, "history": [event_id, ...]}}."""
    cancelled = {
        (event["source"], event["ref"])
        for event in events
        if event["kind"] == "void"
    }
    stock = {}
    seen = set()
    applied = {}
    for event in sorted(events, key=_sort_key):
        if event["kind"] == "void":
            continue

        if (event["source"], event["event_id"]) in cancelled:
            continue
        identity = (event["source"], event["event_id"])
        if identity in seen:
            continue
        seen.add(identity)
        record = stock.setdefault(event["sku"], {"on_hand": 0, "history": []})
        kind, quantity = event["kind"], event["qty"]
        if kind == "void":
            record["on_hand"] -= applied.get((event["source"], event["ref"]), 0)
        elif kind == "receive":
            record["on_hand"] += quantity
        elif kind == "ship":
            record["on_hand"] -= quantity
        elif kind == "adjust":
            record["on_hand"] += quantity
        elif kind == "stocktake":
            record["on_hand"] = quantity
        else:
            raise ValueError(f"unknown event kind: {kind}")
        if kind in ("receive", "adjust"):
            applied[(event["source"], event["event_id"])] = quantity
        elif kind == "ship":
            applied[(event["source"], event["event_id"])] = -quantity
        record["history"].append(event["event_id"])
    return stock
