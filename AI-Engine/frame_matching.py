"""Offline cross-frame visual feature matching; not object identity or a floorplan."""
from pathlib import Path
import json


def match_frames(analysis_dir, max_gap=3, max_features=700):
    import cv2
    folder = Path(analysis_dir).resolve()
    analysis = json.loads((folder / "analysis.json").read_text(encoding="utf-8"))
    frames = analysis.get("frames", [])
    orb = cv2.ORB_create(nfeatures=max_features)
    matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
    features = []
    for frame in frames:
        image = cv2.imread(str(folder / Path(frame["file"]).name), cv2.IMREAD_GRAYSCALE)
        if image is None:
            features.append(([], None))
        else:
            features.append(orb.detectAndCompute(image, None))
    pairs = []
    for i in range(len(frames)):
        for j in range(i + 1, min(len(frames), i + max_gap + 1)):
            kp1, d1 = features[i]
            kp2, d2 = features[j]
            accepted = []
            if d1 is not None and d2 is not None and len(d2) >= 2:
                for neighbors in matcher.knnMatch(d1, d2, k=2):
                    if len(neighbors) == 2 and neighbors[0].distance < 0.75 * neighbors[1].distance:
                        accepted.append(neighbors[0])
            inliers = 0
            if len(accepted) >= 8:
                import numpy as np
                a = np.float32([kp1[m.queryIdx].pt for m in accepted])
                b = np.float32([kp2[m.trainIdx].pt for m in accepted])
                _, mask = cv2.findFundamentalMat(a, b, cv2.FM_RANSAC, 2.0, 0.99)
                if mask is not None:
                    inliers = int(mask.sum())
            pairs.append({"from_frame": i, "to_frame": j, "ratio_test_matches": len(accepted),
                          "geometric_inliers": inliers,
                          "status": "candidate_visual_overlap" if inliers >= 12 else "insufficient_evidence"})
    result = {"schema_version": 1, "source_video_sha256": analysis.get("source_video_sha256"),
              "method": "ORB descriptors + ratio test + fundamental matrix RANSAC",
              "pairs": pairs, "coordinate_system": "image_pixels",
              "warning": "Matches are visual correspondences, not confirmed object identities, 3D locations, metric distances or a floorplan."}
    (folder / "frame_matches.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("analysis_dir")
    parser.add_argument("--max-gap", type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.max_gap <= 30:
        parser.error("--max-gap must be between 1 and 30")
    result = match_frames(args.analysis_dir, args.max_gap)
    print(json.dumps({"pairs": len(result["pairs"]), "candidates": sum(p["status"] == "candidate_visual_overlap" for p in result["pairs"])}, ensure_ascii=False))
