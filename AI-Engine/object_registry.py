"""Offline object identity registry. Never silently merges uncertain observations.

Confirmed object_id fields must be assigned by a human or a separately validated
re-identification pipeline. Visual frame matches alone do not establish identity.
"""
import argparse
import json
from pathlib import Path

KINDS = {'wall_hint', 'door_hint', 'object_hint', 'unknown'}

def build_registry(data):
    if not isinstance(data, dict) or not isinstance(data.get('annotations'), list):
        raise ValueError('Invalid annotation document')
    video_hash = data.get('source_video_sha256')
    if not isinstance(video_hash, str) or len(video_hash) != 64 or any(c not in '0123456789abcdefABCDEF' for c in video_hash):
        raise ValueError('Missing/invalid source video SHA-256')
    frames = data.get('frames', [])
    if not isinstance(frames, list):
        raise ValueError('Invalid frames')
    objects, unresolved = {}, []
    for index, mark in enumerate(data['annotations']):
        if not isinstance(mark, dict) or mark.get('kind') not in KINDS:
            raise ValueError(f'Invalid annotation {index}')
        frame_index = mark.get('frame_index')
        if type(frame_index) is not int or not 0 <= frame_index < len(frames):
            raise ValueError(f'Invalid frame index at {index}')
        for axis in ('x', 'y'):
            val = mark.get(axis)
            if not isinstance(val, (int, float)) or isinstance(val, bool) or not 0 <= val <= 1:
                raise ValueError(f'Invalid normalized coordinate at {index}')
        observation = {'annotation_index': index, 'frame_index': frame_index,
                       'x': mark['x'], 'y': mark['y'], 'kind': mark['kind']}
        identity = mark.get('confirmed_object_id')
        if identity is None:
            unresolved.append(observation)
            continue
        if not isinstance(identity, str) or not 1 <= len(identity) <= 64 or not all(c.isalnum() or c in '_-' for c in identity):
            raise ValueError(f'Invalid confirmed_object_id at {index}')
        item = objects.setdefault(identity, {'object_id': identity, 'kind': mark['kind'], 'observations': [], 'identity_status': 'user_confirmed'})
        if item['kind'] != mark['kind']:
            raise ValueError(f'Conflicting types for {identity}')
        item['observations'].append(observation)
    return {'schema_version': 1, 'source_video_sha256': video_hash.lower(),
            'coordinate_system': 'normalized_image_xy', 'objects': list(objects.values()),
            'unresolved_observations': unresolved,
            'warning': 'Only explicitly confirmed identities are merged. No metric positions or floorplan generated.'}

def main():
    p = argparse.ArgumentParser()
    p.add_argument('annotations_json')
    p.add_argument('--output')
    args = p.parse_args()
    source = Path(args.annotations_json)
    data = json.loads(source.read_text(encoding='utf-8'))
    result = build_registry(data)
    dest = Path(args.output) if args.output else source.with_name('object_registry.json')
    dest.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'Confirmed objects: {len(result["objects"])}; unresolved observations: {len(result["unresolved_observations"])}')

if __name__ == '__main__':
    main()
