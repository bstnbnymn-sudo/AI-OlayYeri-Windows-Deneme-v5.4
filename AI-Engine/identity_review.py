"""Generate fully offline candidate review; apply explicit human decisions only."""
import argparse, json, html, re
from pathlib import Path
from object_registry import build_registry

HASH=re.compile(r"^[0-9a-fA-F]{64}$")

def validate(annotations,candidates):
    if not isinstance(annotations,dict) or not isinstance(candidates,dict): raise ValueError('Invalid inputs')
    h=annotations.get('source_video_sha256','')
    if not isinstance(h,str) or not HASH.fullmatch(h) or candidates.get('source_video_sha256','').lower()!=h.lower():
        raise ValueError('Source video SHA-256 mismatch')
    build_registry(annotations)
    pairs=candidates.get('candidate_pairs')
    if not isinstance(pairs,list): raise ValueError('Invalid candidate pairs')
    seen=set()
    for p in pairs:
        a,b=p.get('annotation_a'),p.get('annotation_b')
        if type(a)!=int or type(b)!=int or not 0<=a<b<len(annotations['annotations']) or (a,b) in seen:
            raise ValueError('Invalid or duplicate candidate pair')
        seen.add((a,b))
        x,y=annotations['annotations'][a],annotations['annotations'][b]
        if x['kind']!=y['kind'] or x['frame_index']==y['frame_index']: raise ValueError('Incompatible pair')
    return h.lower()

def render_review(annotations,candidates):
    h=validate(annotations,candidates)
    pairs=[{'a':p['annotation_a'],'b':p['annotation_b'],'matches':p.get('good_feature_matches',0),
            'kind':annotations['annotations'][p['annotation_a']]['kind'],
            'frame_a':annotations['annotations'][p['annotation_a']]['frame_index'],
            'frame_b':annotations['annotations'][p['annotation_b']]['frame_index']} for p in candidates['candidate_pairs']]
    payload=json.dumps({'source_video_sha256':h,'pairs':pairs},ensure_ascii=False).replace('<','\\u003c')
    page=r"""<!doctype html><html lang="tr"><meta charset="utf-8"><title>Nesne Eşleşme İncelemesi</title>
<style>body{font:15px system-ui;background:#0d1423;color:#e8edf8;max-width:920px;margin:32px auto;padding:0 18px}h1{color:#93c5fd}.pair{background:#1c293b;border:1px solid #34465e;border-radius:12px;padding:18px;margin:14px 0}button{padding:9px 14px;margin:5px;border:0;border-radius:7px;cursor:pointer}button.active{outline:3px solid #60a5fa}small{color:#b7c7dd}#export{background:#60a5fa;color:#08101f;font-weight:bold}</style>
<h1>AI Olay Yeri Kroki · Nesne Eşleşme İncelemesi</h1>
<p>Bu ekran yalnızca aday çiftleri listeler. Görüntüleri ana uygulamadaki video zamanlarından kontrol edin. Eşleşme sayısı kimlik kanıtı değildir. Kararsız bırakmak güvenlidir.</p>
<small id="source"></small><div id="pairs"></div><button id="export">Kararları JSON olarak kaydet</button>
<script>const data=__PAYLOAD__;const decisions={};document.getElementById('source').textContent='Kaynak SHA-256: '+data.source_video_sha256;
const root=document.getElementById('pairs');data.pairs.forEach(p=>{const key=p.a+':'+p.b;const div=document.createElement('section');div.className='pair';const title=document.createElement('h3');title.textContent='İşaret '+p.a+' (kare '+p.frame_a+') ↔ İşaret '+p.b+' (kare '+p.frame_b+')';div.append(title);const note=document.createElement('p');note.textContent='Tür: '+p.kind+' · Görsel eşleşme: '+p.matches;div.append(note);['same','different','unsure'].forEach((v,i)=>{const btn=document.createElement('button');btn.textContent=['Aynı nesne','Farklı nesne','Kararsız'][i];if(v==='unsure')btn.className='active';btn.onclick=()=>{decisions[key]=v;div.querySelectorAll('button').forEach(b=>b.classList.remove('active'));btn.classList.add('active')};div.append(btn)});root.append(div)});
document.getElementById('export').onclick=()=>{const out={schema_version:1,source_video_sha256:data.source_video_sha256,decisions:data.pairs.map(p=>({annotation_a:p.a,annotation_b:p.b,decision:decisions[p.a+':'+p.b]||'unsure'}))};const blob=new Blob([JSON.stringify(out,null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='identity_decisions.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};</script></html>"""
    return page.replace('__PAYLOAD__',payload)

def apply_decisions(annotations,candidates,decisions):
    h=validate(annotations,candidates)
    if decisions.get('source_video_sha256','').lower()!=h: raise ValueError('Decision source mismatch')
    entries=decisions.get('decisions')
    if not isinstance(entries,list): raise ValueError('Invalid decisions')
    allowed={(p['annotation_a'],p['annotation_b']) for p in candidates['candidate_pairs']}
    marks=[dict(a) for a in annotations['annotations']]
    parent=list(range(len(marks)))
    def root(i):
        while parent[i]!=i: i=parent[i]
        return i
    # Existing confirmed IDs are constraints, not overwritten.
    for i,a in enumerate(marks):
        for j in range(i):
            if a.get('confirmed_object_id') and a.get('confirmed_object_id')==marks[j].get('confirmed_object_id'):parent[root(i)]=root(j)
    different=[];seen=set()
    for entry in entries:
        a,b=entry.get('annotation_a'),entry.get('annotation_b');key=(a,b)
        if key not in allowed or key in seen: raise ValueError('Unknown/duplicate decision pair')
        seen.add(key)
        d=entry.get('decision')
        if d not in ('same','different','unsure'):raise ValueError('Unknown decision')
        if d=='different':different.append(key)
    for entry in entries:
        if entry['decision']!='same':continue
        a,b=entry['annotation_a'],entry['annotation_b']
        ra,rb=root(a),root(b)
        if ra==rb:continue
        members_a=[i for i in range(len(marks)) if root(i)==ra]
        members_b=[i for i in range(len(marks)) if root(i)==rb]
        ids={marks[i].get('confirmed_object_id') for i in members_a+members_b if marks[i].get('confirmed_object_id')}
        if len(ids)>1 or any((root(x)==ra and root(y)==rb) or (root(x)==rb and root(y)==ra) for x,y in different):
            raise ValueError('Conflicting identity decisions')
        if any(marks[x]['frame_index']==marks[y]['frame_index'] for x in members_a for y in members_b):
            raise ValueError('Same-frame observations cannot be merged automatically')
        parent[rb]=ra
    if any(root(a)==root(b) for a,b in different):raise ValueError('Contradictory different decision')
    groups={}
    for i in range(len(marks)):groups.setdefault(root(i),[]).append(i)
    for members in groups.values():
        if len(members)<2:continue
        existing=next((marks[i].get('confirmed_object_id') for i in members if marks[i].get('confirmed_object_id')),None)
        new_id=existing or 'OBJ-'+str(min(members)+1).zfill(4)
        for i in members:marks[i]['confirmed_object_id']=new_id
    result=dict(annotations);result['annotations']=marks
    build_registry(result)
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('annotations');p.add_argument('candidates');p.add_argument('--review-html');p.add_argument('--decisions');p.add_argument('--output');args=p.parse_args()
    ann=json.loads(Path(args.annotations).read_text(encoding='utf8'))
    can=json.loads(Path(args.candidates).read_text(encoding='utf8'))
    if args.decisions:
        result=apply_decisions(ann,can,json.loads(Path(args.decisions).read_text(encoding='utf8')))
        path=Path(args.output or 'confirmed_annotations.json');path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    else:
        path=Path(args.review_html or 'identity_review.html');path.write_text(render_review(ann,can),encoding='utf8')
    print(path)
if __name__=='__main__':main()
