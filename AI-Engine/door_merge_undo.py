"""Undo a previously reviewed door merge without modifying the original file."""
import argparse
import json
from pathlib import Path
from door_merge import undo_merge, _write_atomic


def undo_files(current_path, snapshot_path, output_path):
    paths = [Path(p).resolve() for p in (current_path, snapshot_path, output_path)]
    if len(set(paths)) != 3:
        raise ValueError('Input, snapshot and output must be separate files')
    current = json.loads(Path(current_path).read_text(encoding='utf-8'))
    snapshot = json.loads(Path(snapshot_path).read_text(encoding='utf-8'))
    restored = undo_merge(current, snapshot)
    _write_atomic(output_path, restored)
    return restored


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('current_graph')
    parser.add_argument('undo_snapshot')
    parser.add_argument('restored_graph')
    args = parser.parse_args()
    undo_files(args.current_graph, args.undo_snapshot, args.restored_graph)
    print('restored')
