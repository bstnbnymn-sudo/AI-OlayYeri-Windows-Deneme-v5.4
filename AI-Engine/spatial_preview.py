"""Offline, dependency-free SVG review of an externally supplied spatial graph.
This is NOT a measured floor plan or video-derived SLAM result.
"""
import html
import json
import math
from pathlib import Path


def _esc(value):
    return html.escape(str(value), quote=True)


def render_svg(graph, width=900, height=600):
    if not isinstance(graph, dict):
        raise ValueError('graph must be an object')
    if not isinstance(width, int) or not isinstance(height, int) or width < 320 or height < 240:
        raise ValueError('invalid canvas size')
    enabled = graph.get('spatial_memory_enabled', False)
    rooms = graph.get('rooms', []) if enabled else []
    doors = graph.get('doors', []) if enabled else []
    samples = graph.get('camera_path', []) if enabled else []
    if not all(isinstance(x, list) for x in (rooms, doors, samples)):
        raise ValueError('graph collections must be lists')
    from spatial_graph import validate_path
    samples = validate_path(samples)
    ids = [r.get('id') for r in rooms if isinstance(r, dict)]
    if len(ids) != len(rooms) or len(set(ids)) != len(ids) or not all(isinstance(i, str) and i for i in ids):
        raise ValueError('invalid or duplicate room IDs')
    room_set = set(ids)
    for d in doors:
        if not isinstance(d, dict) or d.get('room_a') not in room_set or d.get('room_b') not in room_set or d['room_a'] == d['room_b']:
            raise ValueError('door references invalid rooms')
    for s in samples:
        if s['room_id'] is not None and s['room_id'] not in room_set:
            raise ValueError('path references unknown room')
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<rect width="100%" height="100%" fill="#101827"/>',
             '<text x="24" y="35" fill="#f8fafc" font-family="sans-serif" font-size="21">Mekânsal inceleme / Spatial review</text>',
             '<text x="24" y="58" fill="#fbbf24" font-family="sans-serif" font-size="12">Şematik görünüm — gerçek ölçekli kroki değildir</text>']
    if not enabled:
        parts.append('<text x="24" y="115" fill="#cbd5e1" font-family="sans-serif">Mekânsal hafıza kapalı.</text>')
    else:
        # Room graph positions are deliberately schematic and do not use camera positions.
        cx, cy, radius = width * .73, height * .54, min(width * .19, height * .29)
        positions = {}
        for i, room in enumerate(rooms):
            a = 2 * math.pi * i / max(1, len(rooms)) - math.pi / 2
            positions[room['id']] = (cx + radius * math.cos(a), cy + radius * math.sin(a))
        for door in doors:
            a, b = positions[door['room_a']], positions[door['room_b']]
            parts.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="#38bdf8" stroke-width="3"/>')
            mx, my = (a[0]+b[0])/2, (a[1]+b[1])/2
            parts.append(f'<text x="{mx:.1f}" y="{my-7:.1f}" text-anchor="middle" fill="#e2e8f0" font-family="sans-serif" font-size="11">{_esc(door.get("id", "Kapı"))}</text>')
        for room in rooms:
            x, y = positions[room['id']]
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="31" fill="#1e3a5f" stroke="#93c5fd" stroke-width="2"/>')
            parts.append(f'<text x="{x:.1f}" y="{y+47:.1f}" text-anchor="middle" fill="#f1f5f9" font-family="sans-serif" font-size="12">{_esc(room.get("label") or room["id"])}</text>')
        # Separate camera panel; never falsely align arbitrary camera coordinates with graph nodes.
        parts.append(f'<rect x="20" y="85" width="{width*.43:.1f}" height="{height-115}" rx="10" fill="#172638" stroke="#334155"/>')
        parts.append('<text x="34" y="111" fill="#cbd5e1" font-family="sans-serif" font-size="14">Kamera izi (ölçeksiz)</text>')
        if samples:
            xs, ys = [s['x'] for s in samples], [s['y'] for s in samples]
            minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
            spanx, spany = max(maxx-minx, 1e-9), max(maxy-miny, 1e-9)
            boxw, boxh = width*.43-65, height-200
            pts = [(45+(s['x']-minx)/spanx*boxw, 150+(s['y']-miny)/spany*boxh) for s in samples]
            coords = ' '.join(f'{x:.2f},{y:.2f}' for x,y in pts)
            parts.append(f'<polyline points="{coords}" fill="none" stroke="#fbbf24" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>')
            for i in sorted(set([0, len(pts)-1])):
                x,y = pts[i]
                parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="5" fill="{("#22c55e" if i==0 else "#fb923c")}"/>')
        else:
            parts.append('<text x="34" y="150" fill="#94a3b8" font-family="sans-serif" font-size="12">Henüz kamera konumu girilmedi.</text>')
    parts.append(f'<text x="24" y="{height-14}" fill="#94a3b8" font-family="sans-serif" font-size="11">Kaynak: kullanıcı/harici veri; otomatik video konumlandırması değildir.</text>')
    parts.append('</svg>')
    return '\n'.join(parts)


def save_preview(graph_path, svg_path):
    graph = json.loads(Path(graph_path).read_text(encoding='utf-8'))
    svg = render_svg(graph)
    Path(svg_path).write_text(svg, encoding='utf-8')
    return svg_path


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('graph_json')
    parser.add_argument('output_svg')
    args = parser.parse_args()
    save_preview(args.graph_json, args.output_svg)
