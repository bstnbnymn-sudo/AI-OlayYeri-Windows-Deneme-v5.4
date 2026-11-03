"""Offline, optional room/door topology and externally supplied camera-path data.
Camera samples are NOT estimated from video by this module.
"""
import json
import math
from pathlib import Path


def validate_path(samples):
    """Validate ordered camera samples in an unscaled local 2D coordinate frame."""
    if not isinstance(samples, list):
        raise ValueError("samples must be a list")
    previous = -1
    result = []
    for sample in samples:
        if not isinstance(sample, dict):
            raise ValueError("sample must be an object")
        frame = sample.get("frame")
        if type(frame) is not int or frame < 0 or frame <= previous:
            raise ValueError("frames must be nonnegative strictly increasing integers")
        previous = frame
        for axis in ("x", "y"):
            v = sample.get(axis)
            if type(v) not in (int, float) or not math.isfinite(v):
                raise ValueError("coordinates must be finite numbers")
        room_id = sample.get("room_id")
        if room_id is not None and (not isinstance(room_id, str) or not room_id):
            raise ValueError("room_id must be a nonempty string")
        result.append({"frame": frame, "x": float(sample["x"]), "y": float(sample["y"]), "room_id": room_id})
    return result


def make_graph(memory, samples=None):
    """Export a non-metric, reviewable topology; no guessed geometry."""
    data = memory.export()
    if not memory.enabled:
        return {"schema_version": 1, "spatial_memory_enabled": False, "rooms": [], "doors": [], "transitions": [], "camera_path": [], "coordinate_system": "unscaled_local_2d", "warning": "Spatial memory disabled"}
    path = validate_path(samples or [])
    room_ids = set(memory.rooms)
    for sample in path:
        if sample["room_id"] is not None and sample["room_id"] not in room_ids:
            raise ValueError("camera sample references unknown room")
    data["camera_path"] = path
    data["warning"] = "Room connections are user-supplied; camera coordinates are unscaled and not derived from video."
    return data


def save_graph(memory, destination, samples=None):
    result = make_graph(memory, samples)
    Path(destination).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
