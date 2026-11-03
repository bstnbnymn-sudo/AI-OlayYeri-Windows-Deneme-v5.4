"""Offline, review-only straight-line evidence from video frames.

Image-space Hough lines are NOT wall detection or a floor plan. No door classifier.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path


def extract_lines(image, min_length_fraction=0.12, max_lines=40):
    import cv2
    if image is None or not hasattr(image, 'shape') or len(image.shape) < 2:
        raise ValueError('Invalid image')
    if not 0 < min_length_fraction <= 1 or not 1 <= max_lines <= 200:
        raise ValueError('Invalid extraction limits')
    height, width = image.shape[:2]
    if min(height, width) < 32:
        raise ValueError('Image too small')
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image
    edges = cv2.Canny(gray, 70, 160)
    min_length = max(12, round(min(width, height) * min_length_fraction))
    raw = cv2.HoughLinesP(edges, 1, math.pi / 180, threshold=45,
                          minLineLength=min_length, maxLineGap=12)
    if raw is None:
        return []
    unique = []
    for line in sorted((tuple(map(int, r[0])) for r in raw),
                       key=lambda p: (-math.dist(p[:2], p[2:]), p)):
        x1, y1, x2, y2 = line
        if (x2, y2) < (x1, y1): x1, y1, x2, y2 = x2, y2, x1, y1
        angle = math.atan2(y2-y1, x2-x1) % math.pi
        midpoint = ((x1+x2)/2/width, (y1+y2)/2/height)
        if any(abs(math.sin(angle - prev['angle_rad'])) < .08 and
               math.dist(midpoint, prev['midpoint']) < .035 for prev in unique):
            continue
        unique.append({'x1':round(x1/width,6),'y1':round(y1/height,6),
                       'x2':round(x2/width,6),'y2':round(y2/height,6),
                       'angle_rad':angle,'midpoint':midpoint})
        if len(unique) >= max_lines: break
    for item in unique:
        item.pop('angle_rad'); item.pop('midpoint')
    return unique


def build_review_candidates(analysis, frames_dir, max_per_frame=30):
    import cv2
    if not isinstance(analysis, dict) or not isinstance(analysis.get('frames'), list):
        raise ValueError('Invalid analysis')
    digest = analysis.get('source_video_sha256')
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in '0123456789abcdefABCDEF' for c in digest):
        raise ValueError('Invalid source video digest')
    if not isinstance(max_per_frame, int) or not 1 <= max_per_frame <= 100:
        raise ValueError('Invalid line limit')
    directory = Path(frames_dir)
    proposals = []
    for index, frame in enumerate(analysis['frames']):
        expected = f'frame_{index:04d}.jpg'
        if not isinstance(frame,dict) or frame.get('file') != expected:
            raise ValueError('Unexpected frame filename')
        image = cv2.imread(str(directory / expected))
        if image is None: raise ValueError(f'Missing or invalid frame {expected}')
        lines = extract_lines(image,max_lines=max_per_frame)
        for n,line in enumerate(lines):
            proposals.append({'id':f'img_{index:04d}_{n:03d}', 'frame_index':index,
                              'time_seconds':frame.get('time_seconds'), 'kind':'line_evidence',
                              **line, 'review_status':'pending',
                              'interpretation':'Unclassified image line; NOT a confirmed wall'})
    return {'schema_version':1,'source_video_sha256':digest.lower(),
            'coordinate_system':'normalized_image_xy','not_a_measured_floorplan':True,
            'auto_approved':False,'door_detection_available':False,
            'frame_files':[f'frame_{i:04d}.jpg' for i in range(len(analysis['frames']))],
            'candidates':proposals,
            'warning':'2D image edges only. Perspective and camera motion prevent direct floorplan placement.'}


def save_review_html(document, path):
    """Create a local, read-only visual overlay with safe HTML/JS data encoding."""
    import html
    data=json.dumps(document,ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    page='''<!doctype html><html lang="tr"><meta charset="utf-8"><title>Görüntü çizgi adayları</title>
<style>body{background:#111827;color:#e5e7eb;font:15px system-ui;padding:20px}canvas{max-width:100%;border:1px solid #475569}p{max-width:850px}</style>
<h1>Video karelerinde çizgi adayları</h1><p>Turuncu çizgiler yalnızca görüntüdeki kenar ipuçlarıdır. Duvar, kapı, gerçek mesafe veya kuş bakışı kroki değildir. Hiçbir aday otomatik onaylanmaz.</p>
<label>Kare <select id="frame"></select></label><p><canvas id="preview" width="960" height="540"></canvas></p><p id="count"></p>
<script>const data=DATA;const byFrame={};for(const c of data.candidates){(byFrame[c.frame_index]??=[]).push(c)}
const select=document.getElementById('frame'),canvas=document.getElementById('preview'),ctx=canvas.getContext('2d');
const frameIndices=[...new Set(data.candidates.map(c=>c.frame_index))].sort((a,b)=>a-b);
for(const i of frameIndices){const option=document.createElement('option');option.value=i;option.textContent='Kare '+i;select.append(option)}
function draw(){const i=Number(select.value),lines=byFrame[i]||[];const image=new Image();image.onload=()=>{canvas.width=image.naturalWidth;canvas.height=image.naturalHeight;ctx.drawImage(image,0,0);ctx.strokeStyle='#fb923c';ctx.lineWidth=3;for(const l of lines){ctx.beginPath();ctx.moveTo(l.x1*canvas.width,l.y1*canvas.height);ctx.lineTo(l.x2*canvas.width,l.y2*canvas.height);ctx.stroke()}};image.onerror=()=>{ctx.fillStyle='#0f172a';ctx.fillRect(0,0,canvas.width,canvas.height)};image.src=data.frame_files[i];document.getElementById('count').textContent=lines.length+' sınıflandırılmamış çizgi adayı (görüntü koordinatı)'}select.addEventListener('change',draw);draw();</script></html>'''
    Path(path).write_text(page.replace('DATA',data),encoding='utf-8')


def main():
    parser=argparse.ArgumentParser(description='Offline image-line evidence, not automatic floorplan')
    parser.add_argument('analysis_json'); parser.add_argument('--output',required=True)
    parser.add_argument('--max-per-frame',type=int,default=30)
    args=parser.parse_args()
    source=Path(args.analysis_json)
    analysis=json.loads(source.read_text(encoding='utf-8'))
    doc=build_review_candidates(analysis,source.parent,args.max_per_frame)
    output=Path(args.output)
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
    save_review_html(doc,output.with_suffix('.html'))
    print(f"{len(doc['candidates'])} image-line candidates; review required: {output}")

if __name__=='__main__': main()
