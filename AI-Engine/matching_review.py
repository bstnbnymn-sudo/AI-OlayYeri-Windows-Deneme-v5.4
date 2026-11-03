"""Create a local visual report of candidate cross-frame correspondences."""
import argparse
import html
import json
from pathlib import Path


def build_report(folder, max_pairs=24):
    import cv2
    folder = Path(folder).resolve()
    data = json.loads((folder / "analysis.json").read_text(encoding="utf-8"))
    matches = json.loads((folder / "frame_matches.json").read_text(encoding="utf-8"))
    if matches.get("source_video_sha256") != data.get("source_video_sha256"):
        raise ValueError("Video identities do not match")
    frames = data.get("frames", [])
    orb = cv2.ORB_create(nfeatures=700)
    matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
    cards = []
    count = 0
    for pair in matches.get("pairs", []):
        if count >= max_pairs: break
        i, j = pair.get("from_frame"), pair.get("to_frame")
        if not isinstance(i,int) or not isinstance(j,int) or not (0 <= i < j < len(frames)):
            continue
        # Restrict reads to generated analysis frames, not arbitrary paths.
        if frames[i].get("file") != f"frame_{i:04d}.jpg" or frames[j].get("file") != f"frame_{j:04d}.jpg":
            continue
        a = cv2.imread(str(folder / frames[i]["file"]))
        b = cv2.imread(str(folder / frames[j]["file"]))
        if a is None or b is None: continue
        ka, da = orb.detectAndCompute(a,None)
        kb, db = orb.detectAndCompute(b,None)
        good=[]
        if da is not None and db is not None and len(db)>=2:
            for nn in matcher.knnMatch(da,db,k=2):
                if len(nn)==2 and nn[0].distance < .75*nn[1].distance: good.append(nn[0])
        inlier=[]
        if len(good)>=8:
            import numpy as np
            aa=np.float32([ka[m.queryIdx].pt for m in good]); bb=np.float32([kb[m.trainIdx].pt for m in good])
            _,mask=cv2.findFundamentalMat(aa,bb,cv2.FM_RANSAC,2.0,.99)
            if mask is not None: inlier=[m for m,keep in zip(good,mask.ravel()) if keep]
        preview=cv2.drawMatches(a,ka,b,kb,inlier[:35],None,flags=cv2.DrawMatchesFlags_NOT_DRAW_SINGLE_POINTS)
        name=f"match_{i:04d}_{j:04d}.jpg"
        cv2.imwrite(str(folder/name),preview,[cv2.IMWRITE_JPEG_QUALITY,75])
        cards.append(f'<article><h2>Kare {i} ↔ {j}</h2><p>Geometrik eşleşme: {len(inlier)} · Durum: {html.escape(str(pair.get("status","")))}</p><img src="{name}" alt="Kareler arası aday eşleşmeler"></article>')
        count+=1
    page='<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Kare Eşleşmeleri</title><style>body{background:#0b1220;color:#e5e7eb;font:15px system-ui;margin:0;padding:24px}main{max-width:1100px;margin:auto}h1{color:#93c5fd}article{background:#1e293b;border-radius:12px;padding:16px;margin:16px 0}img{width:100%;height:auto}aside{padding:14px;border-left:4px solid #f59e0b;background:#293447}</style></head><body><main><h1>Görsel kare eşleşmeleri</h1><aside>Bu çizgiler görüntüdeki aday özellik eşleşmeleridir. Aynı nesne kimliğini, gerçek mesafeyi veya doğrulanmış olay yeri krokisini göstermez. İnternet bağlantısı kullanılmaz.</aside>' + ''.join(cards) + '</main></body></html>'
    target=folder/'matches_review.html'
    target.write_text(page,encoding='utf-8')
    return target

if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('analysis_dir'); ap.add_argument('--max-pairs',type=int,default=24)
    args=ap.parse_args()
    if not 1<=args.max_pairs<=100: ap.error('max-pairs must be 1..100')
    print(build_report(args.analysis_dir,args.max_pairs))
