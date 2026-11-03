"""Explicit, reversible door merge for reviewed spatial topology (not automatic vision)."""
import argparse
import copy
import json
import os
import tempfile
from pathlib import Path


def _write_atomic(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.door-', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def merge_confirmed_door(spatial, review, proposal_id, keep_id, source_hash):
    """Return merged graph and complete undo snapshot; never mutate inputs."""
    if spatial.get('spatial_memory_enabled') is not True or review.get('spatial_memory_enabled') is not True:
        raise ValueError('Spatial memory must be enabled')
    if not isinstance(source_hash, str) or len(source_hash) != 64 or any(c not in '0123456789abcdef' for c in source_hash):
        raise ValueError('Invalid video hash')
    if review.get('source_video_sha256') != source_hash:
        raise ValueError('Review source video hash mismatch')
    if spatial.get('source_video_sha256') not in (None, source_hash):
        raise ValueError('Graph source video hash mismatch')
    matches = [r for r in review.get('door_reviews', []) if r.get('proposal_id') == proposal_id]
    if len(matches) != 1 or matches[0].get('decision') != 'same_door' or matches[0].get('status') != 'confirmed_candidate':
        raise ValueError('Exactly one confirmed same-door review required')
    selected = matches[0]
    ids = {selected.get('door_a'), selected.get('door_b')}
    if len(ids) != 2 or keep_id not in ids:
        raise ValueError('Keep ID must be one of two distinct reviewed doors')
    remove_id = next(iter(ids - {keep_id}))
    graph = copy.deepcopy(spatial)
    doors = graph.get('doors', [])
    if not isinstance(doors, list) or len({d['id'] for d in doors}) != len(doors):
        raise ValueError('Invalid door collection')
    by_id = {d['id']: d for d in doors}
    if not ids <= by_id.keys():
        raise ValueError('Reviewed door missing')
    retained, removed = by_id[keep_id], by_id[remove_id]
    if {retained['room_a'], retained['room_b']} != {removed['room_a'], removed['room_b']}:
        raise ValueError('Door endpoints conflict')
    for item in graph.get('transitions', []):
        if item.get('door_id') == remove_id:
            if {item.get('from'), item.get('to')} != {retained['room_a'], retained['room_b']}:
                raise ValueError('Transition endpoints conflict')
            item['door_id'] = keep_id
    evidence = retained.setdefault('evidence', [])
    for entry in removed.get('evidence', []):
        if entry not in evidence:
            evidence.append(entry)
    retained['verified'] = bool(retained.get('verified')) and bool(removed.get('verified'))
    graph['doors'] = [d for d in doors if d['id'] != remove_id]
    graph.setdefault('door_merge_history', []).append({
        'proposal_id': proposal_id, 'kept': keep_id, 'removed': remove_id,
        'source_video_sha256': source_hash, 'review_required': True})
    graph['source_video_sha256'] = source_hash
    undo = {'schema_version': 1, 'operation': 'door_merge', 'before': copy.deepcopy(spatial),
            'after': copy.deepcopy(graph), 'proposal_id': proposal_id, 'source_video_sha256': source_hash}
    return graph, undo


def undo_merge(current, undo):
    if undo.get('operation') != 'door_merge' or current != undo.get('after'):
        raise ValueError('Undo blocked: graph has changed since merge')
    return copy.deepcopy(undo['before'])


def merge_files(spatial_path, review_path, proposal_id, keep_id, output_path, undo_path):
    graph = json.loads(Path(spatial_path).read_text(encoding='utf-8'))
    review = json.loads(Path(review_path).read_text(encoding='utf-8'))
    merged, undo = merge_confirmed_door(graph, review, proposal_id, keep_id, review.get('source_video_sha256'))
    if Path(output_path).resolve() == Path(undo_path).resolve():
        raise ValueError('Output and undo paths must differ')
    _write_atomic(undo_path, undo)
    _write_atomic(output_path, merged)
    return merged


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('spatial_json')
    p.add_argument('review_json')
    p.add_argument('proposal_id')
    p.add_argument('keep_door_id')
    p.add_argument('output_json')
    p.add_argument('undo_json')
    a = p.parse_args()
    result = merge_files(a.spatial_json, a.review_json, a.proposal_id, a.keep_door_id, a.output_json, a.undo_json)
    print(json.dumps({'remaining_doors': len(result['doors']), 'automatic_merge': False}))
