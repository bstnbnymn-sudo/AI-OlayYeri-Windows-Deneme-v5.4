"""Offline, fail-closed review workflow. Does NOT infer a floor plan."""
import argparse
import hashlib
import html
import json
import re
from pathlib import Path

from image_candidates import build_review_candidates, save_review_html
from temporal_evidence import build_tracklets
from camera_motion import analyze_frames

HEX = re.compile(r"^[a-fA-F0-9]{64}$")

def _write(path, doc):
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")

def build_bundle(analysis, frames_dir, *, include_motion=False):
    if not isinstance(analysis, dict) or not isinstance(analysis.get('frames'), list):
        raise ValueError('Invalid analysis manifest')
    digest = analysis.get('source_video_sha256')
    if not isinstance(digest, str) or not HEX.fullmatch(digest):
        raise ValueError('Invalid source video identity')
    if not 1 <= len(analysis['frames']) <= 1000:
        raise ValueError('Unsupported frame count')
    lines = build_review_candidates(analysis, frames_dir)
    tracks = build_tracklets(lines)
    motion = analyze_frames(analysis, frames_dir) if include_motion else None
    for item in (lines, tracks, motion):
        if item is not None and item['source_video_sha256'].lower() != digest.lower():
            raise ValueError('Source identity mismatch')
    return lines, tracks, motion

def create_index(folder, *, frame_count, line_count, track_count, motion_enabled):
    links = [('image_candidates.html','Görüntüdeki çizgi adaylarını incele'),
             ('image_candidates.json','Çizgi kanıtı JSON'),
             ('temporal_tracklets.json','Zamansal çizgi grupları JSON'),
             ('analysis.json','Kaynak analiz manifesti')]
    if motion_enabled: links.append(('motion_review.json','Kamera hareketi inceleme JSON'))
    links.append(('review.html','Video kareleri ve manuel işaretleme'))
    li=''.join('<li><a href="'+html.escape(name,quote=True)+'">'+html.escape(label)+'</a></li>' for name,label in links)
    page="""<!doctype html><html lang="tr"><meta charset="utf-8"><title>AI Olay Yeri - İnceleme Paketi</title>
<style>body{background:#0f172a;color:#e2e8f0;font:16px system-ui;max-width:850px;margin:40px auto;padding:20px}a{color:#93c5fd}li{padding:9px}aside{border-left:4px solid #f59e0;padding:14px;background:#1e293b}</style>
<h1>Video analiz inceleme paketi</h1><aside>Bu çıktı otomatik kroki değildir. Görüntü çizgileri duvar veya kapı olarak doğrulanmamıştır. Gerçek ölçü ve fiziksel oda kimliği çıkarılmaz. İnsan onayı gereklidir.</aside>
<p>Kare sayısı: FRAMES · Çizgi adayı: LINES · Geçici takip grubu: TRACKS</p><ul>LINKS</ul>
<p>Mekânsal hafıza varsayılan olarak kapalıdır. Bu akış otomatik mekânsal birleştirme yapmaz.</p></html>"""
    (folder/'index.html').write_text(page.replace('FRAMES',str(frame_count)).replace('LINES',str(line_count)).replace('TRACKS',str(track_count)).replace('LINKS',li),encoding='utf-8')

def run(analysis_path, output_dir, *, include_motion=False):
    source=Path(analysis_path).resolve()
    output=Path(output_dir).resolve()
    if source.parent != output:
        raise ValueError('For safe local frame links, output must be the analysis directory')
    analysis=json.loads(source.read_text(encoding='utf-8'))
    lines, tracks, motion=build_bundle(analysis,source.parent,include_motion=include_motion)
    _write(output/'image_candidates.json',lines)
    save_review_html(lines,output/'image_candidates.html')
    _write(output/'temporal_tracklets.json',tracks)
    if motion is not None: _write(output/'motion_review.json',motion)
    create_index(output,frame_count=len(analysis['frames']),line_count=len(lines['candidates']),track_count=len(tracks['tracklets']),motion_enabled=include_motion)
    return {'frames':len(analysis['frames']),'lines':len(lines['candidates']),'tracklets':len(tracks['tracklets']),'motion':include_motion}

def main():
    parser=argparse.ArgumentParser(description='Offline video evidence review bundle; no automatic floor plan')
    parser.add_argument('analysis_json')
    parser.add_argument('--motion',action='store_true',help='Include slower ORB/RANSAC image-pair review')
    args=parser.parse_args()
    print(json.dumps(run(args.analysis_json,Path(args.analysis_json).parent,include_motion=args.motion),ensure_ascii=False))

if __name__=='__main__': main()
