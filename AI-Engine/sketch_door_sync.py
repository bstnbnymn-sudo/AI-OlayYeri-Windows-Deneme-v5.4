"""Sync ONLY user-placed door marks against explicitly reviewed graph merge history.

This module never guesses positions, resizes walls, or merges unreviewed IDs.
Coordinates remain normalized *schematic* sketch coordinates, NOT metres.
"""
import argparse
import copy
import json
import math
import os
from pathlib import Path
import tempfile


def _key(item, *options):
    for option in options:
        if option in item:
            return option
    return options[0]


def _nonempty_id(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 128


def _coordinate(item, name):
    value = item.get(_key(item, name, name.lower()))
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError('Invalid normalized coordinate: ' + name)
    return float(value)


def sync_sketch_doors(sketch, graph, *, tolerance=0.000001):
    """Return a NEW sketch with duplicate reviewed doors collapsed safely.

    Items may use WPF record casing (Kind, DoorId, X1...) or camel casing.
    If separate user placements conflict, raise instead of hiding evidence.
    """
    if type(tolerance) not in (float, int) or not 0 <= tolerance <= 0.1:
        raise ValueError('Invalid tolerance')
    if not isinstance(sketch, dict) or not isinstance(graph, dict):
        raise ValueError('Sketch and graph must be objects')
    if graph.get('spatial_memory_enabled') is not True:
        raise ValueError('Spatial memory not enabled in graph')
    digest = graph.get('source_video_sha256')
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
        raise ValueError('Graph source SHA-256 required')
    if sketch.get('source_video_sha256') != digest:
        raise ValueError('Sketch and graph have different source videos')
    doors = graph.get('doors')
    history = graph.get('door_merge_history', [])
    if not isinstance(doors, list) or not isinstance(history, list):
        raise ValueError('Invalid graph doors/history')
    active = set()
    for d in doors:
        if not isinstance(d, dict) or not _nonempty_id(d.get('id')) or d['id'] in active:
            raise ValueError('Invalid/duplicate door in graph')
        active.add(d['id'])
    aliases = {}
    for m in history:
        if not isinstance(m, dict) or m.get('source_video_sha256') != digest or m.get('review_required') is not True:
            raise ValueError('Unverified door merge history')
        a, b = m.get('removed'), m.get('kept')
        if not _nonempty_id(a) or not _nonempty_id(b) or a == b or a in aliases:
            raise ValueError('Inconsistent merge history')
        aliases[a] = b

    def canonical(door_id):
        seen = set()
        while door_id in aliases:
            if door_id in seen:
                raise ValueError('Cycle in door merge history')
            seen.add(door_id)
            door_id = aliases[door_id]
        if door_id not in active:
            raise ValueError('Sketch door not present in current graph: ' + door_id)
        return door_id

    key = _key(sketch, 'items', 'Items')
    items = sketch.get(key)
    if not isinstance(items, list):
        raise ValueError('Sketch items must be a list')
    result = copy.deepcopy(sketch)
    updated = []
    representative = {}
    changed = False
    removed_count = 0
    for item in result[key]:
        if not isinstance(item, dict):
            raise ValueError('Invalid sketch item')
        kind = item.get(_key(item, 'Kind', 'kind'))
        if kind not in ('wall', 'marker', 'door'):
            raise ValueError('Unknown sketch item kind')
        if kind != 'door':
            updated.append(item)
            continue
        id_key = _key(item, 'DoorId', 'doorId')
        old_id = item.get(id_key)
        if not _nonempty_id(old_id):
            raise ValueError('Sketch door requires ID')
        new_id = canonical(old_id)
        coords = tuple(_coordinate(item, field) for field in ('X1', 'Y1', 'X2', 'Y2'))
        if max(abs(coords[0] - coords[2]), abs(coords[1] - coords[3])) > tolerance:
            raise ValueError('Door item must be a point placement')
        if new_id in representative:
            existing = representative[new_id]
            prev = tuple(_coordinate(existing, name) for name in ('X1', 'Y1', 'X2', 'Y2'))
            if any(abs(a - b) > tolerance for a, b in zip(coords, prev)):
                raise ValueError('Conflicting manual door placements: ' + new_id)
            removed_count += 1
            changed = True
            continue
        if old_id != new_id:
            changed = True
        item[id_key] = new_id
        representative[new_id] = item
        updated.append(item)
    result[key] = updated
    return result, {'merged_duplicate_marks': removed_count, 'canonicalized': changed,
                    'remaining_door_marks': len(representative),
                    'automatic_position_estimation': False}


def _atomic_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.sketch-sync-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('sketch_json')
    p.add_argument('spatial_graph_json')
    p.add_argument('output_sketch_json')
    args = p.parse_args()
    sk = json.loads(Path(args.sketch_json).read_text(encoding='utf-8'))
    gr = json.loads(Path(args.spatial_graph_json).read_text(encoding='utf-8'))
    synced, report = sync_sketch_doors(sk, gr)
    if Path(args.output_sketch_json).resolve() == Path(args.sketch_json).resolve():
        raise ValueError('Source sketch may not be overwritten')
    _atomic_json(args.output_sketch_json, synced)
    print(json.dumps(report))


if __name__ == '__main__':
    main()
