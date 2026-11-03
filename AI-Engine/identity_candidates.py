"""Conservative offline visual candidate suggestions. Does NOT assert object identity."""
import argparse
import json
from pathlib import Path


def suggest_candidates(data, image_root, min_matches=10):
    import cv2
    if not isinstance(data, dict) or not isinstance(data.get('annotations'), list):
        raise ValueError('Invalid annotation document')
    video_hash = data.get('source_video_sha256', '')
    if not isinstance(video_hash, str) or len(video_hash) != 64 or any(c not in '0123456789abcdefABCDEF' for c in video_hash):
        raise ValueError('Invalid source video SHA-256')
    frames = data.get('frames', [])
    root = Path(image_root).resolve()
    orb = cv2.ORB_create(nfeatures=400)
    descriptors = []
    for i, a in enumerate(data['annotations']):
        fi = a.get('frame_index')
        if type(fi) is not int or fi < 0 or fi >= len(frames):
            raise ValueError('Invalid frame index')
        frame = frames[fi]
        path_value = frame.get('image_path') or frame.get('path')
        if not isinstance(path_value, str):
            raise ValueError('Frame image_path missing')
        path = (root/path_value).resolve()
        if not path.is_relative_to(root):
            raise ValueError('Frame path outside image root')
        img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if img is None:
            raise ValueError(f'Cannot read frame {fi}: {path_value}')
        x,y = a.get('x'),a.get('y')
        if any(not isinstance(v,(float,int)) or isinstance(v,bool) or not 0<=v<=1 for v in (x,y)):
            raise ValueError('Invalid normalized annotation coordinate')
        if a.get('kind') not in ('object_hint','door_hint','wall_hint','unknown'):
            raise ValueError('Invalid kind')
        # Crop around annotation point. Pixel coordinates are not spatial positions.
        h,w=img.shape
        radius=max(24, int(min(h,w)*0.18))
        cx,cy=round(x*(w-1)),round(y*(h-1))
        crop=img[max(0,cy-radius):min(h,cy+radius),max(0,cx-radius):min(w,cx+radius)]
        _,desc=orb.detectAndCompute(crop,None)
        descriptors.append(desc)
    bf=cv2.BFMatcher(cv2.NORM_HAMMING)
    suggestions=[]
    annotations=data['annotations']
    for i in range(len(annotations)):
        for j in range(i+1,len(annotations)):
            a,b=annotations[i],annotations[j]
            if a['frame_index']==b['frame_index'] or a['kind']!=b['kind']:
                continue
            if a.get('confirmed_object_id') and b.get('confirmed_object_id') and a['confirmed_object_id']!=b['confirmed_object_id']:
                continue
            da,db=descriptors[i],descriptors[j]
            if da is None or db is None or len(da)<2 or len(db)<2:
                continue
            pairs=bf.knnMatch(da,db,k=2)
            good=sum(1 for pair in pairs if len(pair)==2 and pair[0].distance < .7*pair[1].distance)
            if good>=min_matches:
                suggestions.append({'annotation_a':i,'annotation_b':j,'good_feature_matches':good,
                                    'decision':'review_required','identity_confirmed':False})
    suggestions.sort(key=lambda x:-x['good_feature_matches'])
    return {'schema_version':1,'source_video_sha256':video_hash.lower(),
            'candidate_pairs':suggestions,
            'warning':'Visual resemblance is not object identity. No automatic merges, no metric coordinates.'}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('annotations_json')
    p.add_argument('--images',required=True)
    p.add_argument('--output')
    args=p.parse_args()
    source=Path(args.annotations_json)
    result=suggest_candidates(json.loads(source.read_text(encoding='utf-8')),args.images)
    output=Path(args.output) if args.output else source.with_name('identity_candidates.json')
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'Candidate pairs for human review: {len(result["candidate_pairs"])}')

if __name__=='__main__': main()
