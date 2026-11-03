"""Offline video quality and frame sampling engine. No AI reconstruction yet.
Optional: pip install opencv-python (install from an offline wheel when disconnected).
"""
import hashlib
import argparse
import html
import json
import os
import platform
from pathlib import Path

def capabilities():
    try:
        import cv2
        opencv = cv2.__version__
    except ImportError:
        opencv = None
    return {"engine_version": "0.8.0", "offline": True,
            "platform": platform.platform(), "cpu_threads": os.cpu_count(),
            "opencv_version": opencv, "video_sampling_available": opencv is not None,
            "video_reconstruction_available": False, "object_detection_available": False}

def create_review_report(result, output_dir):
    """Create an entirely offline, self-contained-in-folder HTML review page.

    This is a diagnostics viewer, not a reconstructed map or evidence validation.
    """
    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    frames = result.get("frames", [])
    pairs = result.get("motion", {}).get("pairs", [])
    rows = []
    for i, frame in enumerate(frames):
        # Only reference known, generated filenames; never inject arbitrary paths.
        filename = frame.get("file", "")
        safe_file = filename if filename == f"frame_{i:04d}.jpg" else ""
        sharp = float(frame.get("sharpness_score", 0))
        bright = float(frame.get("mean_brightness", 0))
        issues = []
        if sharp < 45: issues.append("Bulanıklık uyarısı")
        if bright < 35: issues.append("Düşük ışık")
        pair = pairs[i-1] if i > 0 and i-1 < len(pairs) else None
        if pair and pair.get("tracked_features", 0) < 12: issues.append("Zayıf takip")
        status = ", ".join(issues) if issues else "Belirgin uyarı yok"
        thumbnail = f'<img loading="lazy" src="{safe_file}" alt="Kare {i}" />' if safe_file else "Görsel yok"
        rows.append(f'<tr><td>{i}</td><td>{float(frame.get("time_seconds", 0)):.1f} sn</td><td>{thumbnail}</td><td>{sharp:.1f}</td><td>{bright:.1f}</td><td>{html.escape(status)}</td></tr>')
    source = html.escape(Path(result.get("source_video", "")).name)
    quality = result.get("quality", {})
    document = f"""<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Yerel Video Analiz İncelemesi</title><style>
body{{background:#0f172a;color:#e2e8f0;font:15px system-ui,Segoe UI,sans-serif;margin:0;padding:24px}}main{{max-width:1100px;margin:auto}}h1{{color:#93c5fd}}.note{{background:#1e293b;padding:16px;border-left:4px solid #f59e0b;border-radius:8px}}table{{width:100%;border-collapse:collapse;margin-top:20px}}td,th{{border-bottom:1px solid #334155;padding:10px;text-align:left}}th{{background:#1e293b}}img{{max-width:180px;max-height:110px;object-fit:contain}}.scroll{{overflow:auto}}small{{color:#94a3b8}}
</style></head><body><main><h1>Video analiz incelemesi</h1><p>Kaynak: {source}</p><p class="note">Bu rapor yalnızca kare kalitesi ve görüntü takibi için tanısal uyarılar gösterir. Otomatik kroki, gerçek mesafe veya doğrulanmış kamera güzergâhı değildir. Eşikler sezgiseldir.</p><p>İncelenen kare: {len(frames)} · Bulanıklık uyarısı: {int(quality.get("frames_with_low_sharpness", 0))} · Düşük ışık: {int(quality.get("frames_with_low_brightness", 0))} · Zayıf takip: {int(quality.get("pairs_with_weak_tracking", 0))}</p><div class="scroll"><table><thead><tr><th>Kare</th><th>Zaman</th><th>Önizleme</th><th>Netlik skoru</th><th>Parlaklık</th><th>İnceleme</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div><p><small>Görüntüler yerel analiz klasöründen yüklenir; internet veya uzak sunucu kullanılmaz. Orijinal video değiştirilmez.</small></p></main></body></html>"""
    # Browser-only, offline annotation UI. Coordinates refer to the IMAGE, not the floor plan.
    annotation_ui = r"""
<section class="note" style="margin-top:20px"><h2>Kare üzerine işaretleme (v0.8)</h2>
<p>Bu işaretler yalnızca seçilen video karesinin 2B piksel koordinatlarıdır; duvar konumu, mesafe veya kuş bakışı kroki değildir.</p>
<label>Kare <select id="frameChoice"></select></label>
<label>Tür <select id="kind"><option value="wall_hint">Duvar ipucu</option><option value="door_hint">Kapı ipucu</option><option value="object_hint">Nesne ipucu</option><option value="unknown">Diğer</option></select></label>
<label>Not <input id="note" maxlength="180" placeholder="Açıklama (isteğe bağlı)"></label>
<p>Görsel üzerinde tıklayarak işaret ekleyin. Kaydet düğmesi JSON dosyasını bilgisayarınıza indirir.</p>
<div style="position:relative;display:inline-block;max-width:100%;line-height:0"><img id="annotImage" style="max-width:100%;max-height:480px;width:auto;height:auto;cursor:crosshair" alt="İşaretlenecek kare"><canvas id="overlay" style="position:absolute;inset:0;width:100%;height:100%;pointer-events:none"></canvas></div>
<p><button id="undoMark">Son işareti geri al</button> <button id="saveMarks">İşaretleri JSON indir</button></p><p id="markStatus" aria-live="polite"></p>
</section>
<script>
(()=>{
const frames=FRAME_DATA_PLACEHOLDER;
const select=document.getElementById('frameChoice'),image=document.getElementById('annotImage'),canvas=document.getElementById('overlay');
const status=document.getElementById('markStatus'),marks=[];
frames.forEach((f,i)=>{const opt=document.createElement('option');opt.value=i;opt.textContent=`Kare ${i} (${f.time_seconds} sn)`;select.appendChild(opt)});
function draw(){const rect=image.getBoundingClientRect();if(!rect.width||!rect.height)return;canvas.width=Math.round(rect.width);canvas.height=Math.round(rect.height);const c=canvas.getContext('2d');c.fillStyle='#fb923c';c.strokeStyle='#111827';c.lineWidth=2;marks.filter(m=>m.frame_index===Number(select.value)).forEach(m=>{const x=m.x*canvas.width,y=m.y*canvas.height;c.beginPath();c.arc(x,y,6,0,Math.PI*2);c.fill();c.stroke()});status.textContent=`Toplam ${marks.length} işaret`}
function show(){const f=frames[Number(select.value)];if(!f)return;image.src=f.file;image.onload=draw}
select.addEventListener('change',show);window.addEventListener('resize',draw);
image.addEventListener('click',e=>{const r=image.getBoundingClientRect();if(!r.width||!r.height)return;const x=Math.min(1,Math.max(0,(e.clientX-r.left)/r.width)),y=Math.min(1,Math.max(0,(e.clientY-r.top)/r.height));const i=Number(select.value);marks.push({frame_index:i,time_seconds:frames[i].time_seconds,kind:document.getElementById('kind').value,x:Number(x.toFixed(6)),y:Number(y.toFixed(6)),note:document.getElementById('note').value});draw()});
document.getElementById('undoMark').onclick=()=>{marks.pop();draw()};
document.getElementById('saveMarks').onclick=()=>{const data={schema_version:1,source_video_sha256:'VIDEO_HASH_PLACEHOLDER',coordinate_system:'normalized_image_xy',not_a_floorplan:true,frames:frames.map((f,i)=>({index:i,file:f.file,time_seconds:f.time_seconds,width:f.width,height:f.height})),annotations:marks};const blob=new Blob([JSON.stringify(data,null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='frame_annotations.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
if(frames.length)show();else status.textContent='İşaretlenecek kare bulunamadı';
})();
</script>
"""
    # JSON escapes strings for JS, then neutralizes script-breaking '<' characters.
    frame_data = [{"file": f["file"], "time_seconds": f["time_seconds"], "width": f.get("width"), "height": f.get("height")} for f in frames]
    annotation_ui = annotation_ui.replace('VIDEO_HASH_PLACEHOLDER', str(result.get('source_video_sha256', '')))
    annotation_ui = annotation_ui.replace('FRAME_DATA_PLACEHOLDER', json.dumps(frame_data, ensure_ascii=False).replace('<', '\\u003c'))
    document = document.replace('</main></body>', annotation_ui + '</main></body>')
    report_path = out / "review.html"
    report_path.write_text(document, encoding="utf-8")
    return str(report_path)

def file_sha256(path):
    """Streaming digest: no video bytes leave this computer."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def inspect_video(path, output_dir, interval_seconds=2.0, max_frames=60, max_width=960, motion=False, camera=None):
    if interval_seconds <= 0 or max_frames < 1 or max_width < 64:
        raise ValueError("Invalid analysis limits")
    try:
        import cv2
    except ImportError as exc:
        raise RuntimeError("OpenCV missing: install opencv-python from an offline wheel") from exc
    if camera is not None:
        if not all(isinstance(camera.get(k), (int, float)) and __import__("math").isfinite(camera[k]) for k in ("fx", "fy", "cx", "cy")):
            raise ValueError("Camera intrinsics must be finite numbers")
        if camera["fx"] <= 0 or camera["fy"] <= 0 or camera["cx"] < 0 or camera["cy"] < 0:
            raise ValueError("Invalid camera intrinsics")
    source = Path(path).resolve()
    if not source.is_file():
        raise FileNotFoundError(str(source))
    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    capture = cv2.VideoCapture(str(source))
    if not capture.isOpened():
        raise RuntimeError("Cannot decode video")
    frames = []
    motion_pairs = []
    previous_gray = None
    previous_points = None
    relative_poses = []
    try:
        fps = float(capture.get(cv2.CAP_PROP_FPS))
        count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        duration = count / fps if fps > 0 and count > 0 else None
        for index in range(max_frames):
            timestamp_ms = index * interval_seconds * 1000
            if duration is not None and timestamp_ms >= duration * 1000:
                break
            capture.set(cv2.CAP_PROP_POS_MSEC, timestamp_ms)
            ok, frame = capture.read()
            if not ok:
                break
            height, width = frame.shape[:2]
            if width > max_width:
                frame = cv2.resize(frame, (max_width, round(height * max_width / width)))
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            brightness = float(gray.mean())
            if motion and previous_gray is not None:
                next_points = None
                status = None
                points = cv2.goodFeaturesToTrack(previous_gray, maxCorners=250, qualityLevel=0.02, minDistance=9)
                tracked = 0
                median_displacement = None
                if points is not None and len(points) >= 8:
                    next_points, status, _ = cv2.calcOpticalFlowPyrLK(previous_gray, gray, points, None)
                    if next_points is not None and status is not None:
                        import numpy as np
                        good = status.reshape(-1) == 1
                        delta = next_points.reshape(-1, 2)[good] - points.reshape(-1, 2)[good]
                        tracked = int(len(delta))
                        if tracked:
                            median_displacement = round(float(np.median(np.linalg.norm(delta, axis=1))), 2)
                # Geometric consistency: RANSAC homography in image coordinates.
                # This is NOT a metric camera pose or a floorplan.
                inliers = None
                inlier_ratio = None
                if points is not None and next_points is not None and status is not None:
                    good = status.reshape(-1) == 1
                    old_xy = points.reshape(-1, 2)[good]
                    new_xy = next_points.reshape(-1, 2)[good]
                    if len(old_xy) >= 8:
                        _, mask = cv2.findHomography(old_xy, new_xy, cv2.RANSAC, 3.0)
                        if mask is not None:
                            inliers = int(mask.sum())
                            inlier_ratio = round(inliers / len(old_xy), 3)
                pose = {"status": "not_estimated", "reason": "calibrated camera intrinsics required"}
                if camera is not None and points is not None and next_points is not None and status is not None:
                    good = status.reshape(-1) == 1
                    old_xy = points.reshape(-1, 2)[good]
                    new_xy = next_points.reshape(-1, 2)[good]
                    if len(old_xy) >= 12:
                        import numpy as np
                        K = np.array([[camera["fx"], 0, camera["cx"]], [0, camera["fy"], camera["cy"]], [0, 0, 1]], dtype=float)
                        E, mask = cv2.findEssentialMat(old_xy, new_xy, K, method=cv2.RANSAC, prob=0.999, threshold=1.5)
                        if E is not None and E.shape == (3, 3):
                            count_inliers, R, t, _ = cv2.recoverPose(E, old_xy, new_xy, K, mask=mask)
                            if count_inliers >= 8:
                                pose = {"status": "relative_pose_estimated", "rotation_matrix": R.round(6).tolist(),
                                        "translation_direction": t.reshape(-1).round(6).tolist(),
                                        "pose_inliers": int(count_inliers),
                                        "warning": "Translation direction only; unknown scale. Sequential directions cannot be added as metric trajectory."}
                            else:
                                pose = {"status": "insufficient_inliers", "pose_inliers": int(count_inliers)}
                        else:
                            pose = {"status": "degenerate_geometry"}
                    else:
                        pose = {"status": "insufficient_matches"}
                relative_poses.append(pose)
                motion_pairs.append({"from_frame": index-1, "to_frame": index,
                                     "tracked_features": tracked,
                                     "median_pixel_displacement": median_displacement,
                                     "homography_inliers": inliers,
                                     "homography_inlier_ratio": inlier_ratio,
                                     "relative_pose": pose,
                                     "interpretation": "2D image correspondence only; not a camera trajectory"})
            previous_gray = gray
            name = f"frame_{index:04d}.jpg"
            if not cv2.imwrite(str(out / name), frame):
                raise RuntimeError("Could not save frame")
            frames.append({"file": name, "time_seconds": round(index * interval_seconds, 3),
                           "sharpness_score": round(sharpness, 2),
                           "mean_brightness": round(brightness, 2), "width": int(frame.shape[1]), "height": int(frame.shape[0])})
        quality = {
            "frames_with_low_sharpness": sum(f["sharpness_score"] < 45 for f in frames),
            "frames_with_low_brightness": sum(f["mean_brightness"] < 35 for f in frames),
            "pairs_with_weak_tracking": sum(p["tracked_features"] < 12 for p in motion_pairs),
            "warning": "Heuristic thresholds; not calibrated measurement or probability."
        }
        result = {"schema_version": 4, "analysis_kind": "frame_motion_diagnostics", "quality": quality, "calibration": {"intrinsics_resized_frame_pixels": camera, "note": "Camera distortion not modeled; values must match analyzed resized frame"}, "source_video": str(source), "source_video_sha256": file_sha256(source), "duration_seconds": duration,
                  "fps": fps if fps > 0 else None, "frames": frames, "review": {"low_sharpness_frame_indices": [i for i, f in enumerate(frames) if f["sharpness_score"] < 45], "low_brightness_frame_indices": [i for i, f in enumerate(frames) if f["mean_brightness"] < 35], "weak_tracking_pair_indices": [i for i, p in enumerate(motion_pairs) if p["tracked_features"] < 12]}, "spatial_data": {"coordinate_system": "unresolved", "scale": "unknown", "walls": [], "doors": [], "objects": [], "floorplan_status": "not_generated", "annotation_coordinate_system": "normalized_image_xy"},
                  "motion": {"pairs_analyzed": len(motion_pairs),
                             "relative_poses_estimated": sum(p["status"] == "relative_pose_estimated" for p in relative_poses),
                             "pairs_with_tracks": sum(p["tracked_features"] > 0 for p in motion_pairs),
                             "pairs": motion_pairs,
                             "warning": "Pixel displacement is NOT camera pose, scale, or distance."},
                  "note": "Image feature tracking and RANSAC homography are diagnostics only. Relative camera pose only if intrinsics supplied; no metric distance, room geometry or floorplan generated."}
        (out / "analysis.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        create_review_report(result, out)
        return result
    finally:
        capture.release()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--capabilities", action="store_true")
    parser.add_argument("--video")
    parser.add_argument("--output")
    parser.add_argument("--interval", type=float, default=2.0)
    parser.add_argument("--max-frames", type=int, default=60)
    parser.add_argument("--motion", action="store_true")
    parser.add_argument("--fx", type=float, help="Focal length x in resized-frame pixels")
    parser.add_argument("--fy", type=float, help="Focal length y in resized-frame pixels")
    parser.add_argument("--cx", type=float, help="Principal point x in resized-frame pixels")
    parser.add_argument("--cy", type=float, help="Principal point y in resized-frame pixels")
    args = parser.parse_args()
    try:
        if args.video:
            if not args.output: parser.error("--output required with --video")
            camera_values = (args.fx, args.fy, args.cx, args.cy)
            if any(v is not None for v in camera_values) and not all(v is not None for v in camera_values):
                parser.error("--fx --fy --cx --cy must be supplied together")
            if all(v is not None for v in camera_values) and (args.fx <= 0 or args.fy <= 0):
                parser.error("focal lengths must be positive")
            camera = dict(zip(("fx", "fy", "cx", "cy"), camera_values)) if all(v is not None for v in camera_values) else None
            result = inspect_video(args.video, args.output, args.interval, args.max_frames, motion=args.motion, camera=camera)
        else:
            result = capabilities()
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except Exception as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        raise SystemExit(1)
