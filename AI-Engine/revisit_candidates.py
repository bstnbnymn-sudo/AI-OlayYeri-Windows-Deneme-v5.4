"""Conservative non-adjacent frame overlap suggestions, never automatic room/door merges."""
import argparse
import json
from pathlib import Path


def find_revisits(analysis_dir, min_separation=8, min_inliers=14, max_frames=250, max_pairs=15000):
    if not 2 <= min_separation <= 10000 or not 8 <= min_inliers <= 500:
        raise ValueError('invalid matching thresholds')
    if not 2 <= max_frames <= 1000 or not 1 <= max_pairs <= 100000:
        raise ValueError('invalid resource limits')
    import cv2
    import numpy as np
    folder = Path(analysis_dir).resolve()
    analysis = json.loads((folder / 'analysis.json').read_text(encoding='utf-8'))
    frames = analysis.get('frames', [])
    if not isinstance(frames, list):
        raise ValueError('frames must be a list')
    if len(frames) > max_frames:
        raise ValueError('too many frames; raise --max-frames explicitly or sample the video')
    orb = cv2.ORB_create(nfeatures=650)
    matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
    descriptors = []
    for frame in frames:
        name = frame.get('file')
        if not isinstance(name, str) or not name or Path(name).name != name:
            raise ValueError('frame files must be plain filenames')
        img = cv2.imread(str(folder / name), cv2.IMREAD_GRAYSCALE)
        if img is None:
            descriptors.append(([], None))
        else:
            descriptors.append(orb.detectAndCompute(img, None))
    candidates = []
    evaluated = 0
    for i in range(len(frames)):
        for j in range(i + min_separation, len(frames)):
            if evaluated >= max_pairs:
                break
            evaluated += 1
            k1, d1 = descriptors[i]
            k2, d2 = descriptors[j]
            if d1 is None or d2 is None or len(d1) < 2 or len(d2) < 2:
                continue
            good = []
            for neighbors in matcher.knnMatch(d1, d2, k=2):
                if len(neighbors) == 2 and neighbors[0].distance < .72 * neighbors[1].distance:
                    good.append(neighbors[0])
            if len(good) < min_inliers:
                continue
            p1 = np.float32([k1[m.queryIdx].pt for m in good])
            p2 = np.float32([k2[m.trainIdx].pt for m in good])
            if len(np.unique(p1, axis=0)) < 8 or len(np.unique(p2, axis=0)) < 8:
                continue
            try:
                _, mask = cv2.findFundamentalMat(p1, p2, cv2.FM_RANSAC, 2.0, .99)
            except cv2.error:
                mask = None
            inliers = int(mask.sum()) if mask is not None else 0
            if inliers < min_inliers:
                try:
                    _, hmask = cv2.findHomography(p1, p2, cv2.RANSAC, 2.0)
                    inliers = max(inliers, int(hmask.sum()) if hmask is not None else 0)
                except cv2.error:
                    pass
            if inliers >= min_inliers:
                candidates.append({'from_frame': i, 'to_frame': j,
                                   'ratio_test_matches': len(good), 'geometric_inliers': inliers,
                                   'status': 'needs_review', 'confirmed_same_place': False})
        if evaluated >= max_pairs:
            break
    result = {'schema_version': 1, 'source_video_sha256': analysis.get('source_video_sha256'),
              'spatial_memory_enabled': True, 'method': 'ORB + ratio test + fundamental matrix or homography RANSAC',
              'min_frame_separation': min_separation, 'evaluated_pairs': evaluated,
              'truncated_by_pair_limit': evaluated >= max_pairs,
              'candidates': candidates,
              'warning': 'Visual overlap is not proof of same room or door; no automatic merge, metric trajectory, or floorplan.'}
    (folder / 'revisit_candidates.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return result


def run(analysis_dir, enabled=True, **kwargs):
    if not enabled:
        return {'schema_version': 1, 'spatial_memory_enabled': False, 'candidates': [],
                'warning': 'Optional revisit detection disabled; no images processed.'}
    return find_revisits(analysis_dir, **kwargs)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Offline non-adjacent visual revisit suggestions')
    parser.add_argument('analysis_dir')
    parser.add_argument('--min-separation', type=int, default=8)
    parser.add_argument('--min-inliers', type=int, default=14)
    parser.add_argument('--max-frames', type=int, default=250)
    parser.add_argument('--max-pairs', type=int, default=15000)
    parser.add_argument('--disable', action='store_true')
    args = parser.parse_args()
    result = run(args.analysis_dir, enabled=not args.disable, min_separation=args.min_separation,
                 min_inliers=args.min_inliers, max_frames=args.max_frames, max_pairs=args.max_pairs)
    print(json.dumps({'candidates': len(result['candidates']), 'enabled': result['spatial_memory_enabled']}, ensure_ascii=False))
