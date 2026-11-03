"""Review door identity proposals without ever silently merging spatial graph nodes."""
import argparse
import json
from pathlib import Path

DECISIONS = {'same_door', 'different_door', 'unsure'}


def review_doors(spatial_path, proposals_path, decisions_path, output_path):
    spatial = json.loads(Path(spatial_path).read_text(encoding='utf-8'))
    proposals = json.loads(Path(proposals_path).read_text(encoding='utf-8'))
    decisions = json.loads(Path(decisions_path).read_text(encoding='utf-8'))
    if not spatial.get('spatial_memory_enabled', True):
        raise ValueError('Spatial memory is disabled')
    doors = {d['id']: d for d in spatial.get('doors', [])}
    if len(doors) != len(spatial.get('doors', [])):
        raise ValueError('Duplicate door identifiers')
    source_hash = proposals.get('source_video_sha256')
    if not isinstance(source_hash, str) or len(source_hash) != 64 or any(c not in '0123456789abcdef' for c in source_hash):
        raise ValueError('Invalid source SHA-256')
    if decisions.get('source_video_sha256') != source_hash:
        raise ValueError('Source video SHA-256 mismatch')
    proposal_by_id = {}
    for p in proposals.get('proposals', []):
        pid = p.get('proposal_id')
        a, b = p.get('door_a'), p.get('door_b')
        if not isinstance(pid, str) or not pid or pid in proposal_by_id or a == b or a not in doors or b not in doors:
            raise ValueError('Invalid or duplicate proposal')
        proposal_by_id[pid] = p
    reviewed = {}
    for d in decisions.get('decisions', []):
        pid, choice = d.get('proposal_id'), d.get('decision')
        if pid not in proposal_by_id or pid in reviewed or choice not in DECISIONS:
            raise ValueError('Invalid or duplicate decision')
        reviewed[pid] = choice
    results = []
    for pid, p in proposal_by_id.items():
        a, b = doors[p['door_a']], doors[p['door_b']]
        choice = reviewed.get(pid, 'unsure')
        # A door can only be identical when it connects the same two known rooms.
        compatible = {a['room_a'], a['room_b']} == {b['room_a'], b['room_b']}
        if choice == 'same_door' and not compatible:
            raise ValueError('Cannot confirm identical doors with conflicting room endpoints')
        results.append({'proposal_id': pid, 'door_a': a['id'], 'door_b': b['id'],
                        'decision': choice, 'endpoint_compatible': compatible,
                        'status': 'confirmed_candidate' if choice == 'same_door' else 'reviewed' if choice == 'different_door' else 'needs_review'})
    result = {'schema_version': 1, 'source_video_sha256': source_hash,
              'spatial_memory_enabled': True, 'door_reviews': results,
              'automatic_door_merge': False,
              'warning': 'Confirmed candidates are NOT merged. Explicit editor action and evidence inspection are required.'}
    Path(output_path).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('spatial_json')
    parser.add_argument('proposals_json')
    parser.add_argument('decisions_json')
    parser.add_argument('output_json')
    args = parser.parse_args()
    result = review_doors(args.spatial_json, args.proposals_json, args.decisions_json, args.output_json)
    print(json.dumps({'reviewed': len(result['door_reviews']), 'automatic_door_merge': False}))
