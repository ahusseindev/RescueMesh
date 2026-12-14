"""Scenario JSON configuration loader.  OWNER: Environment & Traffic"""
import json
import math
from pathlib import Path

from environment.incident_generator import (
    validate_bursts,
    validate_max_victims,
    validate_severity_weights,
)

REQUIRED_KEYS = (
    "seed",
    "nodes",
    "edges",
    "ambulances",
    "hospitals",
    "incident_rate_per_step",
    "steps",
)

DEFAULTS = {
    "hospital_capacity": 10,
    "events": [],
}

INT_BOUNDS = {
    "seed": (None, None),
    "nodes": (1, None),
    "edges": (0, None),
    "ambulances": (0, None),
    "hospitals": (0, None),
    "steps": (1, None),
    "hospital_capacity": (1, None),
}


def _validate_int(name, value, min_val=None, max_val=None):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"Field '{name}' must be an int, got {type(value).__name__}")
    if min_val is not None and value < min_val:
        raise ValueError(f"Field '{name}' must be >= {min_val}, got {value}")
    if max_val is not None and value > max_val:
        raise ValueError(f"Field '{name}' must be <= {max_val}, got {value}")


def _validate_rate(name, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Field '{name}' must be a number, got {type(value).__name__}")
    if not math.isfinite(value) or not (0.0 <= value <= 1.0):
        raise ValueError(f"Field '{name}' must be in [0.0, 1.0], got {value}")


def _validate_events(events):
    if not isinstance(events, list):
        raise ValueError(f"Field 'events' must be a list, got {type(events).__name__}")
    for idx, event in enumerate(events):
        if not isinstance(event, dict):
            raise ValueError(f"Event at index {idx} must be an object, got {type(event).__name__}")
        if "t" not in event or "type" not in event:
            raise ValueError(f"Event at index {idx} must contain 't' and 'type'")
        _validate_int(f"events[{idx}].t", event["t"], min_val=0)
        if not isinstance(event["type"], str) or not event["type"].strip():
            raise ValueError(f"Event at index {idx} field 'type' must be a non-empty string")


def load_scenario(path):
    """Load and validate a flat scenario JSON file into a RescueModel-compatible dict."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Scenario config in {path} must be a JSON object")
    missing = [k for k in REQUIRED_KEYS if k not in data]
    if missing:
        raise ValueError(f"Scenario config missing required keys: {', '.join(missing)}")

    cfg = {**DEFAULTS, **data}
    for name, (min_val, max_val) in INT_BOUNDS.items():
        _validate_int(name, cfg[name], min_val=min_val, max_val=max_val)
    _validate_rate("incident_rate_per_step", cfg["incident_rate_per_step"])
    _validate_events(cfg["events"])
    if "strict_messages" in cfg and not isinstance(cfg["strict_messages"], bool):
        raise ValueError(
            f"Field 'strict_messages' must be a bool, got {type(cfg['strict_messages']).__name__}"
        )
    if "severity_weights" in cfg:
        validate_severity_weights(cfg["severity_weights"])
    if "max_victims" in cfg:
        validate_max_victims(cfg["max_victims"])
    if "bursts" in cfg:
        validate_bursts(cfg["bursts"])

    cfg["events"] = list(cfg["events"])
    return cfg
