"""Optional, review-only frame overlap graph. Never equates physical doors or rooms."""
import argparse
import json
from pathlib import Path


def build_graph(analysis, reviewed, *, enabled=False):
    if not isinstance(enabled, bool):
        raise ValueError('enabled must be boolean')
    if not enabled:
        return {'schema_version': 1, 'spatial_memory_enabled': False, 'nodes': [],
                'edges': [], 'warning': 'Optional graph disabled; no identity inferred.'}
    if not isinstance(analysis, dict) or not isinstance(reviewed, dict):
        raise ValueError('invalid documents')
    digest = analysis.get('source_video_sha256')
    if not isinstance(digest, str) or len(digest) != 64 or any(ch not in '0123456789abcdefABCDEF' for ch in digest):
        raise ValueError('invalid video digest')
    if digest.lower() != str(reviewed.get('source_video_sha256', '')).lower():
        raise ValueError('video digest mismatch')
    frames = analysis.get('frames')
    candidates = reviewed.get('candidates')
    if not isinstance(frames, list) or len(frames) > 1000 or not isinstance(candidates, list) or len(candidates) > 100000:
        raise ValueError('invalid or oversized input')
    edges = []
    seen = set()
    for candidate in candidates:
        if not isinstance(candidate, dict):
            raise ValueError('invalid candidate')
        a, b = candidate.get('from_frame'), candidate.get('to_frame')
        if type(a) is not int or type(b) is not int or not 0 <= a < b < len(frames):
            raise ValueError('invalid frame pair')
        if (a, b) in seen:
            raise ValueError('duplicate pair')
        seen.add((a, b))
        decision = candidate.get('review_decision', 'unsure')
        if decision not in ('same_place', 'different_place', 'unsure'):
            raise ValueError('invalid decision')
        if candidate.get('confirmed_same_place') is True and decision != 'same_place':
            raise ValueError('inconsistent review')
        edges.append({'from_frame': a, 'to_frame': b, 'decision': decision,
                      'user_reviewed': decision != 'unsure',
                      'physical_door_identity_confirmed': False,
                      'physical_room_identity_confirmed': False})
    return {'schema_version': 1, 'source_video_sha256': digest.lower(),
            'spatial_memory_enabled': True,
            'nodes': [{'frame_index': i} for i in range(len(frames))],
            'edges': edges, 'auto_merge': False, 'transitive_inference': False,
            'warning': 'Edges describe reviewed image overlap only. No automatic room/door merge, metric coordinates, or transitive closure.'}


def export_graph(analysis_path, reviewed_path, output_path, *, enabled=False):
    analysis = json.loads(Path(analysis_path).read_text(encoding='utf-8')) if enabled else {}
    reviewed = json.loads(Path(reviewed_path).read_text(encoding='utf-8')) if enabled else {}
    graph = build_graph(analysis, reviewed, enabled=enabled)
    Path(output_path).write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding='utf-8')
    return graph


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Optional human-reviewed image-overlap graph')
    parser.add_argument('analysis_json')
    parser.add_argument('revisit_reviewed_json')
    parser.add_argument('--output', required=True)
    parser.add_argument('--enable', action='store_true')
    args = parser.parse_args()
    result = export_graph(args.analysis_json, args.revisit_reviewed_json, args.output, enabled=args.enable)
    print(f"Graph: {len(result['nodes'])} nodes, {len(result['edges'])} review edges")
