"""Offline, human-reviewed revisit candidates; never merges door/room identities."""
import argparse
import html
import json
from pathlib import Path

VALID = {'same_place', 'different_place', 'unsure'}


def _load(folder):
    folder = Path(folder).resolve()
    analysis = json.loads((folder / 'analysis.json').read_text(encoding='utf-8'))
    candidates = json.loads((folder / 'revisit_candidates.json').read_text(encoding='utf-8'))
    if analysis.get('source_video_sha256') != candidates.get('source_video_sha256'):
        raise ValueError('source video SHA-256 mismatch')
    frames = analysis.get('frames')
    if not isinstance(frames, list):
        raise ValueError('invalid frames')
    seen = set()
    for c in candidates.get('candidates', []):
        a, b = c.get('from_frame'), c.get('to_frame')
        if not isinstance(a, int) or isinstance(a, bool) or not isinstance(b, int) or isinstance(b, bool) or not 0 <= a < b < len(frames):
            raise ValueError('invalid candidate frame index')
        if (a, b) in seen:
            raise ValueError('duplicate candidate')
        seen.add((a, b))
    for frame in frames:
        name = frame.get('file')
        if not isinstance(name, str) or not name or Path(name).name != name or name in ('.', '..'):
            raise ValueError('unsafe frame filename')
    return folder, analysis, candidates


def create_review(folder, output=None):
    folder, analysis, data = _load(folder)
    rows = []
    for c in data['candidates']:
        a, b = c['from_frame'], c['to_frame']
        fa, fb = analysis['frames'][a]['file'], analysis['frames'][b]['file']
        rows.append(f'<section><h3>Kare {a} ↔ {b} · Geometrik eşleşme: {int(c.get("geometric_inliers", 0))}</h3>'
                    f'<div class="images"><img src="{html.escape(fa, quote=True)}" alt="Kare {a}">'
                    f'<img src="{html.escape(fb, quote=True)}" alt="Kare {b}"></div>'
                    f'<label>Karar: <select data-a="{a}" data-b="{b}"><option value="unsure">Kararsız</option>'
                    '<option value="same_place">Aynı yer olabilir (onay)</option>'
                    '<option value="different_place">Farklı yer</option></select></label></section>')
    sha = json.dumps(data.get('source_video_sha256'), ensure_ascii=True)
    page = """<!doctype html><html lang="tr"><meta charset="utf-8"><title>Geri dönüş incelemesi</title>
<style>body{background:#101827;color:#edf2fa;font:15px system-ui;margin:2rem auto;max-width:1000px;padding:0 1rem}section{background:#1c293c;padding:1rem;margin:1rem 0;border-radius:12px}.images{display:flex;gap:1rem;flex-wrap:wrap}.images img{max-width:48%;max-height:280px;object-fit:contain}select,button{padding:.7rem;margin:.7rem;background:#eaf0fa;color:#152032;border:0;border-radius:6px}</style>
<h1>Geri dönüş adayları</h1><p>Görsel benzerlik aynı oda veya kapıyı kanıtlamaz. Bu kararlar hiçbir kapıyı otomatik birleştirmez.</p>
<button id="export">Kararları JSON olarak kaydet</button>""" + ''.join(rows) + """
<script>document.getElementById('export').addEventListener('click',()=>{
const decisions=Array.from(document.querySelectorAll('select')).map(s=>({from_frame:Number(s.dataset.a),to_frame:Number(s.dataset.b),decision:s.value}));
const payload={schema_version:1,source_video_sha256:""" + sha + """,decisions};
const blob=new Blob([JSON.stringify(payload,null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);
const a=document.createElement('a');a.href=url;a.download='revisit_decisions.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
});</script></html>"""
    target = Path(output).resolve() if output else folder / 'revisit_review.html'
    # Relative image paths are only valid when HTML lives beside extracted frames.
    if target.parent != folder:
        raise ValueError('HTML must be saved in analysis folder to display frames safely')
    target.write_text(page, encoding='utf-8')
    return target


def apply_decisions(folder, decisions_path, output=None):
    folder, _, data = _load(folder)
    decisions = json.loads(Path(decisions_path).read_text(encoding='utf-8'))
    if decisions.get('source_video_sha256') != data.get('source_video_sha256'):
        raise ValueError('decision SHA-256 mismatch')
    valid_pairs = {(c['from_frame'], c['to_frame']) for c in data['candidates']}
    selected = {}
    for d in decisions.get('decisions', []):
        key = (d.get('from_frame'), d.get('to_frame'))
        if key not in valid_pairs or key in selected or d.get('decision') not in VALID:
            raise ValueError('invalid, duplicate, or unknown decision')
        selected[key] = d['decision']
    reviewed = []
    for c in data['candidates']:
        item = dict(c)
        decision = selected.get((c['from_frame'], c['to_frame']), 'unsure')
        item['review_decision'] = decision
        item['status'] = 'reviewed' if decision != 'unsure' else 'needs_review'
        item['confirmed_same_place'] = decision == 'same_place'
        item['automatic_room_or_door_merge'] = False
        reviewed.append(item)
    result = {'schema_version': 1, 'source_video_sha256': data.get('source_video_sha256'),
              'candidates': reviewed, 'warning': 'Same-place review does not establish same door or room; no automatic identity merge.'}
    target = Path(output) if output else folder / 'revisit_reviewed.json'
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('analysis_dir')
    parser.add_argument('--decisions')
    args = parser.parse_args()
    if args.decisions:
        print(json.dumps({'reviewed': len(apply_decisions(args.analysis_dir, args.decisions)['candidates'])}))
    else:
        print(create_review(args.analysis_dir))
