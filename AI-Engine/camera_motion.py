"""Conservative camera-motion evidence between sampled frames.

A homography relates image planes; it is NOT camera pose, metric scale, or a
floor-plan transform. No inferred door/wall identities are auto-approved.
"""
import argparse
import json
import math
from pathlib import Path


def estimate_pair(first, second, *, min_matches=18, min_inliers=12, min_ratio=0.45):
    import cv2
    import numpy as np
    if first is None or second is None or first.ndim not in (2, 3) or second.ndim not in (2, 3):
        raise ValueError('Invalid frames')
    if first.shape[:2] != second.shape[:2] or min(first.shape[:2]) < 64:
        raise ValueError('Frames must have matching dimensions >=64')
    if min_matches < 8 or min_inliers < 4 or not 0 < min_ratio <= 1:
        raise ValueError('Invalid thresholds')
    gray_a = cv2.cvtColor(first, cv2.COLOR_BGR2GRAY) if first.ndim == 3 else first
    gray_b = cv2.cvtColor(second, cv2.COLOR_BGR2GRAY) if second.ndim == 3 else second
    detector = cv2.ORB_create(nfeatures=1200)
    kp_a, desc_a = detector.detectAndCompute(gray_a, None)
    kp_b, desc_b = detector.detectAndCompute(gray_b, None)
    result = {'status': 'insufficient_evidence', 'keypoints_first': len(kp_a),
              'keypoints_second': len(kp_b), 'good_matches': 0,
              'inliers': 0, 'inlier_ratio': 0.0, 'homography': None,
              'physical_loop_closure_confirmed': False, 'metric_pose_available': False}
    if desc_a is None or desc_b is None or len(desc_a) < 2 or len(desc_b) < 2:
        return result
    matches = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(desc_a, desc_b, k=2)
    good = [m for pair in matches if len(pair) == 2 for m, n in [pair] if m.distance < .72*n.distance]
    result['good_matches'] = len(good)
    if len(good) < min_matches:
        return result
    src = np.float32([kp_a[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst = np.float32([kp_b[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    h, mask = cv2.findHomography(src, dst, cv2.RANSAC, 3.0)
    if h is None or mask is None or not np.isfinite(h).all():
        return result
    inliers = int(mask.sum())
    ratio = inliers/len(good)
    result.update(inliers=inliers, inlier_ratio=round(ratio, 4))
    if inliers < min_inliers or ratio < min_ratio or abs(float(np.linalg.det(h))) < 1e-10:
        return result
    h = h / h[2, 2] if abs(h[2, 2]) > 1e-9 else h
    if not np.isfinite(h).all() or np.max(np.abs(h)) > 1e7:
        return result
    result.update(status='candidate_for_review', homography=[[round(float(v), 8) for v in row] for row in h])
    return result


def analyze_frames(analysis, directory, *, max_pairs=300):
    import cv2
    if not isinstance(analysis, dict) or not isinstance(analysis.get('frames'), list):
        raise ValueError('Invalid analysis')
    digest = analysis.get('source_video_sha256')
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in '0123456789abcdefABCDEF' for c in digest):
        raise ValueError('Invalid video digest')
    frames = analysis['frames']
    if not 1 <= len(frames) <= max_pairs + 1 or not 1 <= max_pairs <= 1000:
        raise ValueError('Invalid frame count')
    directory = Path(directory)
    output = []
    previous = None
    for i, frame in enumerate(frames):
        filename = f'frame_{i:04d}.jpg'
        if not isinstance(frame, dict) or frame.get('file') != filename:
            raise ValueError('Unexpected frame name')
        current = cv2.imread(str(directory / filename))
        if current is None:
            raise ValueError(f'Missing frame: {filename}')
        if previous is not None:
            report = estimate_pair(previous, current)
            output.append({'from_frame': i-1, 'to_frame': i, **report})
        previous = current
    return {'schema_version': 1, 'source_video_sha256': digest.lower(),
            'coordinate_system': 'image_homography', 'auto_approved': False,
            'physical_loop_closure_confirmed': False, 'metric_pose_available': False,
            'pairs': output, 'warning': 'Image homographies are not floor-plan coordinates or physical identities.'}


def main():
    parser = argparse.ArgumentParser(description='Review-only camera-motion evidence')
    parser.add_argument('analysis_json')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    path = Path(args.analysis_json)
    doc = analyze_frames(json.loads(path.read_text(encoding='utf-8')), path.parent)
    Path(args.output).write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"{len(doc['pairs'])} frame pairs; physical identities unconfirmed")

if __name__ == '__main__':
    main()
