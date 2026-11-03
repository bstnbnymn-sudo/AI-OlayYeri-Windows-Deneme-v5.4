"""Review-gated schematic suggestions. No image-space-to-floorplan inference.

Candidate coordinates MUST be provided by a human in normalized drawing space.
All input is untrusted, and no candidate is ever accepted automatically.
"""
import copy
import hashlib
import json
import math
import re
from pathlib import Path

KINDS = {'wall', 'opening', 'marker'}
HEX64 = re.compile(r'^[a-fA-F0-9]{64}$')

def _coord(value):
    if type(value) not in (float, int) or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError('Expected finite normalized drawing coordinate')
    return float(value)

def _hash(value):
    if not isinstance(value, str) or not HEX64.fullmatch(value):
        raise ValueError('Invalid source video sha256')
    return value.lower()

def validate_proposals(document):
    if not isinstance(document, dict) or document.get('schema_version') != 1:
        raise ValueError('Invalid proposal schema')
    if document.get('coordinate_system') != 'normalized_schematic_xy' or document.get('not_a_measured_floorplan') is not True:
        raise ValueError('Proposals are schematic only')
    video_hash = _hash(document.get('source_video_sha256'))
    candidates = document.get('candidates')
    if not isinstance(candidates, list) or len(candidates) > 2000:
        raise ValueError('Invalid candidate list')
    ids = set()
    clean = []
    for entry in candidates:
        if not isinstance(entry, dict): raise ValueError('Invalid candidate')
        identifier = entry.get('id')
        if not isinstance(identifier, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', identifier) or identifier in ids:
            raise ValueError('Duplicate or invalid candidate id')
        ids.add(identifier)
        kind = entry.get('kind')
        if kind not in KINDS: raise ValueError('Unknown candidate kind')
        coordinates = [_coord(entry.get(k)) for k in ('x1','y1','x2','y2')]
        if kind != 'marker' and math.dist(coordinates[:2], coordinates[2:]) < 1e-5:
            raise ValueError('Zero length candidate')
        frames = entry.get('source_frames')
        if not isinstance(frames, list) or not frames or len(frames) > 100 or any(type(f) is not int or f < 0 for f in frames):
            raise ValueError('Source frame evidence required')
        if len(frames) != len(set(frames)): raise ValueError('Duplicate frame references')
        note = entry.get('note', '')
        if not isinstance(note, str) or len(note) > 300: raise ValueError('Invalid note')
        clean.append(dict(id=identifier,kind=kind,x1=coordinates[0],y1=coordinates[1],x2=coordinates[2],y2=coordinates[3],source_frames=frames,note=note))
    return {'schema_version':1,'source_video_sha256':video_hash,'coordinate_system':'normalized_schematic_xy','not_a_measured_floorplan':True,'candidates':clean}

def decisions_template(proposals):
    p = validate_proposals(proposals)
    return {'schema_version':1,'source_video_sha256':p['source_video_sha256'],
            'decisions':[{'id':c['id'],'decision':'pending'} for c in p['candidates']]}

def apply_review(proposals, decisions, sketch=None):
    p = validate_proposals(proposals)
    if not isinstance(decisions,dict) or decisions.get('schema_version') != 1 or _hash(decisions.get('source_video_sha256')) != p['source_video_sha256']:
        raise ValueError('Review video identity mismatch')
    rows = decisions.get('decisions')
    if not isinstance(rows,list) or len(rows) > 2000: raise ValueError('Invalid decisions')
    allowed = {c['id']:c for c in p['candidates']}
    chosen = set()
    for d in rows:
        if not isinstance(d,dict) or d.get('id') not in allowed or d['id'] in chosen or d.get('decision') not in ('approved','rejected','pending'):
            raise ValueError('Invalid or repeated decision')
        chosen.add(d['id'])
    approved = {d['id'] for d in rows if d['decision'] == 'approved'}
    if sketch is None: sketch = {'items':[]}
    if not isinstance(sketch,dict) or not isinstance(sketch.get('items'),list): raise ValueError('Invalid sketch')
    result = copy.deepcopy(sketch)
    existing = {item.get('CandidateId') for item in result['items'] if isinstance(item,dict) and item.get('CandidateId')}
    if len(existing) != sum(1 for item in result['items'] if isinstance(item,dict) and item.get('CandidateId')):
        raise ValueError('Existing duplicate candidate ids')
    for c in p['candidates']:
        if c['id'] not in approved or c['id'] in existing: continue
        result['items'].append({'Kind':c['kind'],'X1':c['x1'],'Y1':c['y1'],'X2':c['x2'],'Y2':c['y2'],
                                'CandidateId':c['id'],'SourceFrames':c['source_frames'],
                                'SourceVideoSha256':p['source_video_sha256'],'VerifiedByHuman':True})
    return result

def export_approved(proposals, decisions):
    p = validate_proposals(proposals)
    sketch = apply_review(p,decisions)
    return {'schema_version':1,'source_video_sha256':p['source_video_sha256'],
            'coordinate_system':'normalized_schematic_xy','not_a_measured_floorplan':True,
            'items':sketch['items']}

def main():
    import argparse
    parser=argparse.ArgumentParser(description='Manual review gate for schematic candidates')
    parser.add_argument('proposals'); parser.add_argument('--template'); parser.add_argument('--decisions'); parser.add_argument('--output')
    args=parser.parse_args()
    p=validate_proposals(json.loads(Path(args.proposals).read_text(encoding='utf-8')))
    if args.template:
        Path(args.template).write_text(json.dumps(decisions_template(p),ensure_ascii=False,indent=2),encoding='utf-8')
    if args.decisions:
        if not args.output: parser.error('--output is required with --decisions')
        d=json.loads(Path(args.decisions).read_text(encoding='utf-8'))
        Path(args.output).write_text(json.dumps(export_approved(p,d),ensure_ascii=False,indent=2),encoding='utf-8')
    elif not args.template: parser.error('Provide --template or --decisions and --output')
if __name__=='__main__': main()
