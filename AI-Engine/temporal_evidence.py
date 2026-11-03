"""Conservative image-space line tracklets; NOT physical wall/door identities.

Frames are grouped only when the camera's apparent view is sufficiently stable.
Tracklet matches are heuristic and always pending human review.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path


def _line(row):
    if not isinstance(row, dict) or row.get('kind') != 'line_evidence':
        raise ValueError('Expected image-line evidence')
    coords = [row.get(k) for k in ('x1','y1','x2','y2')]
    if any(type(v) not in (float,int) or not math.isfinite(v) or not 0 <= v <= 1 for v in coords):
        raise ValueError('Invalid normalized image coordinates')
    if math.dist(coords[:2], coords[2:]) < 0.02:
        raise ValueError('Degenerate line')
    return tuple(float(v) for v in coords)


def _feature(coords):
    x1,y1,x2,y2=coords
    return ((x1+x2)/2,(y1+y2)/2, math.atan2(y2-y1,x2-x1)%math.pi,
            math.dist((x1,y1),(x2,y2)))


def _distance(a,b):
    ax,ay,aa,al=_feature(a); bx,by,ba,bl=_feature(b)
    angle=abs(aa-ba); angle=min(angle,math.pi-angle)
    return math.hypot(ax-bx,ay-by),angle,abs(al-bl)


def build_tracklets(doc, *, max_gap=1, midpoint_tolerance=.055, angle_tolerance=.12):
    if not isinstance(doc,dict) or doc.get('coordinate_system') != 'normalized_image_xy' or doc.get('auto_approved') is not False:
        raise ValueError('Only unapproved image-space evidence is supported')
    digest=doc.get('source_video_sha256')
    if not isinstance(digest,str) or len(digest)!=64 or any(c not in '0123456789abcdefABCDEF' for c in digest):
        raise ValueError('Invalid video hash')
    rows=doc.get('candidates')
    if not isinstance(rows,list) or len(rows)>100000: raise ValueError('Invalid candidate count')
    if type(max_gap) is not int or not 0<=max_gap<=3: raise ValueError('Invalid gap')
    if not 0<midpoint_tolerance<=.15 or not 0<angle_tolerance<=.5: raise ValueError('Invalid thresholds')
    ordered=[]; seen=set()
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get('id'),str) or r['id'] in seen or len(r['id'])>100:
            raise ValueError('Invalid evidence ID')
        seen.add(r['id'])
        frame=r.get('frame_index')
        if type(frame) is not int or frame<0: raise ValueError('Invalid frame index')
        ordered.append((frame,r['id'],_line(r)))
    ordered.sort(key=lambda x:(x[0],x[1]))
    tracks=[]
    for frame,identifier,line in ordered:
        options=[]
        for index,t in enumerate(tracks):
            gap=frame-t['last_frame']
            if not 1<=gap<=max_gap+1: continue
            mid,ang,length=_distance(t['last_line'],line)
            if mid<=midpoint_tolerance and ang<=angle_tolerance and length<=.16:
                options.append((mid+ang*.2+length*.1,index))
        options.sort()
        if options:
            _,index=options[0]
            t=tracks[index]
            t['evidence_ids'].append(identifier); t['frame_indices'].append(frame)
            t['last_frame']=frame; t['last_line']=line
        else:
            tracks.append({'evidence_ids':[identifier], 'frame_indices':[frame],
                           'last_frame':frame,'last_line':line})
    return {'schema_version':1,'source_video_sha256':digest.lower(),
            'coordinate_system':'normalized_image_xy','not_a_measured_floorplan':True,
            'auto_approved':False,'physical_identity_confirmed':False,
            'door_detection_available':False,
            'tracklets':[{'id':f'track_{i:05d}','evidence_ids':t['evidence_ids'],
                          'frame_indices':t['frame_indices'],
                          'review_status':'pending',
                          'warning':'Apparent image-line continuity, not a confirmed physical wall'}
                         for i,t in enumerate(tracks)],
            'warning':'Camera motion, parallax, and viewpoint changes can break or falsely connect tracks. Never place directly in floorplan.'}


def main():
    p=argparse.ArgumentParser(description='Review-only image-space line tracking')
    p.add_argument('image_candidates_json'); p.add_argument('--output',required=True)
    a=p.parse_args()
    source=json.loads(Path(a.image_candidates_json).read_text(encoding='utf-8'))
    result=build_tracklets(source)
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f"{len(result['tracklets'])} tentative tracklets; all pending review")

if __name__=='__main__': main()
