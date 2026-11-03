"""Optional spatial memory module. Coordinates are arbitrary local 2D units, NOT meters."""
from dataclasses import dataclass, field
from typing import Optional
import json

@dataclass
class SpatialMemory:
    enabled: bool = True
    rooms: dict = field(default_factory=dict)
    doors: dict = field(default_factory=dict)
    transitions: list = field(default_factory=list)

    def add_room(self, room_id, label=""):
        if room_id in self.rooms:
            return self.rooms[room_id]
        self.rooms[room_id] = {"id": room_id, "label": label}
        return self.rooms[room_id]

    def add_door(self, door_id, room_a, room_b, evidence=None):
        if not self.enabled:
            return None
        if room_a == room_b or room_a not in self.rooms or room_b not in self.rooms:
            raise ValueError("Door requires two different existing rooms")
        if door_id in self.doors:
            existing = self.doors[door_id]
            if {existing['room_a'], existing['room_b']} != {room_a, room_b}:
                raise ValueError("Door ID conflicts with room connections")
            if evidence is not None and evidence not in existing['evidence']:
                existing['evidence'].append(evidence)
            return existing
        self.doors[door_id] = {"id": door_id, "room_a": room_a, "room_b": room_b,
                               "evidence": [evidence] if evidence is not None else [], "verified": False}
        return self.doors[door_id]

    def record_transition(self, door_id, from_room, to_room, frame):
        if not self.enabled:
            return None
        door = self.doors[door_id]
        if {from_room, to_room} != {door['room_a'], door['room_b']}:
            raise ValueError("Transition does not match door endpoints")
        item = {"door_id": door_id, "from": from_room, "to": to_room, "frame": frame}
        self.transitions.append(item)
        return item

    def propose_match(self, candidate_id, known_id, confidence, evidence):
        """Suggestion only: never automatically merges door identities."""
        if not self.enabled:
            return None
        if not 0 <= confidence <= 1:
            raise ValueError("confidence must be 0..1")
        return {"candidate_id": candidate_id, "known_id": known_id,
                "confidence": confidence, "evidence": evidence, "status": "needs_review"}

    def export(self):
        return {"schema_version": 1, "spatial_memory_enabled": self.enabled,
                "coordinate_system": "unscaled_local_2d", "rooms": list(self.rooms.values()),
                "doors": list(self.doors.values()), "transitions": self.transitions}


def load_settings(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return bool(data.get("spatial_memory_enabled", True))
