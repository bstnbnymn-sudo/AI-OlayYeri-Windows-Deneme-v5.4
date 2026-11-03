"""Synthetic demonstration ONLY: no video analysis, measurements or evidential claim."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'AI-Engine'))
from door_merge import merge_confirmed_door
from sketch_door_sync import sync_sketch_doors
from project_archive import create_archive, read_archive

HASH = 'a' * 64  # Fake hash for deterministic example, NOT a video hash.


def main(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    graph = {'schema_version': 1, 'source_video_sha256': HASH, 'spatial_memory_enabled': True,
             'rooms': [{'id': 'R-H', 'label': 'Koridor'}, {'id': 'R-1', 'label': 'Oda 1'}],
             'doors': [{'id': 'K-001', 'room_a': 'R-H', 'room_b': 'R-1', 'evidence': ['f10'], 'verified': True},
                       {'id': 'K-005', 'room_a': 'R-1', 'room_b': 'R-H', 'evidence': ['f150'], 'verified': True}],
             'transitions': [{'door_id': 'K-001', 'from': 'R-H', 'to': 'R-1', 'frame': 10},
                             {'door_id': 'K-005', 'from': 'R-1', 'to': 'R-H', 'frame': 150}]}
    review = {'spatial_memory_enabled': True, 'source_video_sha256': HASH,
              'door_reviews': [{'proposal_id': 'P-1', 'door_a': 'K-001', 'door_b': 'K-005',
                                'decision': 'same_door', 'status': 'confirmed_candidate'}]}
    sketch = {'source_video_sha256': HASH, 'version': 3, 'videoPath': None, 'frameMarks': [],
              'items': [{'Kind': 'wall', 'X1': .1, 'Y1': .2, 'X2': .9, 'Y2': .2, 'DoorId': None},
                        *[{'Kind': 'door', 'X1': .6, 'Y1': .2, 'X2': .6, 'Y2': .2, 'DoorId': k} for k in ('K-001', 'K-005')]]}
    merged, undo = merge_confirmed_door(graph, review, 'P-1', 'K-001', HASH)
    unified, stats = sync_sketch_doors(sketch, merged)
    undo['sketch_before'] = sketch['items']
    undo['sketch_after'] = unified['items']
    files = {'sketch.json': unified, 'spatial_graph.json': merged,
             'door_review.json': review, 'merge_undo.json': undo}
    create_archive(folder / 'ornek.aiok', video_sha256=HASH, spatial_memory_enabled=False, files=files)
    manifest, loaded = read_archive(folder / 'ornek.aiok')
    assert len(loaded['sketch.json']['items']) == 2
    assert [t['door_id'] for t in merged['transitions']] == ['K-001', 'K-001']
    for name, data in files.items():
        (folder / name).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({'demo': 'synthetic_only', 'doors_in_graph': len(merged['doors']),
                      'door_marks_in_sketch': 1, 'preserved_walls': 1,
                      'memory_option_saved': manifest['spatial_memory_enabled'],
                      'door_merge_stats': stats}, ensure_ascii=False))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python Examples/demo_v3.py OUTPUT_FOLDER')
    main(sys.argv[1])
