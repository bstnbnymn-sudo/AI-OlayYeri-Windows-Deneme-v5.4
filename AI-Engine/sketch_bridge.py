"""Offline identity-to-sketch bridge. Never infers physical position from image pixels."""
import argparse
import json
import math
from pathlib import Path
from object_registry import build_registry


def build_sketch(annotations, placements=None):
    registry = build_registry(annotations)
    placements = placements or {}
    if not isinstance(placements, dict):
        raise ValueError('Placements must be an object')
    ids = {obj['object_id'] for obj in registry['objects']}
    if set(placements) - ids:
        raise ValueError('Placement refers to an unknown object ID')
    items = []
    for obj in registry['objects']:
        oid = obj['object_id']
        item = {'id': oid, 'kind': obj['kind'], 'observation_count': len(obj['observations']),
                'source_annotation_indices': [v['annotation_index'] for v in obj['observations']],
                'source_frame_indices': sorted({v['frame_index'] for v in obj['observations']}),
                'placement_status': 'unplaced', 'position': None}
        if oid in placements:
            place = placements[oid]
            if not isinstance(place, dict) or set(place) != {'x', 'y'}:
                raise ValueError('Placement must contain only x and y')
            if any(type(place[k]) not in (int, float) or not math.isfinite(place[k]) or not 0 <= place[k] <= 1 for k in ('x', 'y')):
                raise ValueError('Placement coordinates must be finite normalized values')
            item['position'] = {'x': place['x'], 'y': place['y']}
            item['placement_status'] = 'manual_unscaled'
        items.append(item)
    return {'schema_version': 1, 'source_video_sha256': registry['source_video_sha256'],
            'coordinate_system': 'normalized_sketch_xy_unscaled', 'objects': items,
            'unresolved_observations': registry['unresolved_observations'],
            'warnings': ['Image coordinates are not floorplan coordinates.',
                         'No automatic positions or metric distances have been inferred.',
                         'Manual placements are schematic and must be verified.']}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('confirmed_annotations')
    p.add_argument('--placements', help='Optional JSON mapping confirmed object IDs to normalized sketch x/y')
    p.add_argument('--output', default='sketch_objects.json')
    args = p.parse_args()
    ann = json.loads(Path(args.confirmed_annotations).read_text(encoding='utf-8'))
    placements = json.loads(Path(args.placements).read_text(encoding='utf-8')) if args.placements else None
    result = build_sketch(ann, placements)
    Path(args.output).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'Exported {len(result["objects"])} distinct confirmed objects; {len(result["unresolved_observations"])} unresolved observations')


if __name__ == '__main__':
    main()
