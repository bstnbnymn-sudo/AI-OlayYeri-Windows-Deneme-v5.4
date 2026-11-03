"""Offline human annotation validation and review; no image-to-plan projection."""
import argparse
import hashlib
import html
import json
import math
import re
from pathlib import Path

KINDS = {"wall_hint", "door_hint", "object_hint", "unknown"}
HEX = re.compile(r"[a-fA-F0-9]{64}\Z")

def validate(analysis, annotations):
    if not isinstance(analysis, dict) or not isinstance(annotations, dict):
        raise ValueError("Invalid document")
    digest = analysis.get("source_video_sha256")
    if not isinstance(digest, str) or not HEX.fullmatch(digest):
        raise ValueError("Invalid video SHA-256")
    if digest.lower() != str(annotations.get("source_video_sha256", "")).lower():
        raise ValueError("Different source video")
    if annotations.get("coordinate_system") != "normalized_image_xy" or annotations.get("not_a_floorplan") is not True:
        raise ValueError("Annotations must explicitly be image-space hints")
    frames = analysis.get("frames")
    marks = annotations.get("annotations")
    if not isinstance(frames, list) or not 1 <= len(frames) <= 1000:
        raise ValueError("Invalid frames")
    if not isinstance(marks, list) or len(marks) > 10000:
        raise ValueError("Invalid annotation count")
    validated=[]
    for n, mark in enumerate(marks):
        if not isinstance(mark, dict): raise ValueError("Invalid mark")
        idx=mark.get("frame_index")
        if type(idx) is not int or not 0 <= idx < len(frames):
            raise ValueError("Invalid frame index")
        if mark.get("kind") not in KINDS: raise ValueError("Invalid hint type")
        for axis in ("x", "y"):
            value=mark.get(axis)
            if type(value) not in (float, int) or not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError("Invalid image coordinate")
        note=mark.get("note", "")
        if not isinstance(note,str) or len(note)>180: raise ValueError("Invalid note")
        if "time_seconds" in mark:
            time=mark["time_seconds"]
            frame_time=frames[idx].get("time_seconds")
            if type(time) not in (float,int) or type(frame_time) not in (float,int) or not math.isfinite(time) or abs(time-frame_time)>0.01:
                raise ValueError("Frame time mismatch")
        validated.append({"id":f"hint-{n:05d}","frame_index":idx,"kind":mark["kind"],
                          "x":mark["x"],"y":mark["y"],"note":note,"decision":"pending"})
    return {"schema_version":1,"source_video_sha256":digest.lower(),
            "coordinate_system":"normalized_image_xy","not_a_floorplan":True,
            "hints":validated,"automatic_floorplan_items":[],
            "warning":"Image-space hints only; no physical walls, doors or measurements are inferred."}

def apply_decisions(review, decisions):
    if not isinstance(decisions,dict) or decisions.get("source_video_sha256") != review["source_video_sha256"]:
        raise ValueError("Review source mismatch")
    entries=decisions.get("decisions",[])
    if not isinstance(entries,list): raise ValueError("Invalid decisions")
    ids={h["id"] for h in review["hints"]}
    seen=set(); selected={}
    for entry in entries:
        if not isinstance(entry,dict): raise ValueError("Invalid decision")
        key=entry.get("id"); decision=entry.get("decision")
        if key not in ids or key in seen or decision not in ("approved","rejected","pending"):
            raise ValueError("Invalid, duplicate or unknown decision")
        seen.add(key); selected[key]=decision
    output={**review,"hints":[{**hint,"decision":selected.get(hint["id"],"pending")} for hint in review["hints"]]}
    output["automatic_floorplan_items"]=[]
    return output

def review_page(review):
    rows=[]
    for h in review["hints"]:
        rows.append('<tr><td>'+html.escape(h['id'])+'</td><td>'+str(h['frame_index'])+'</td><td>'+html.escape(h['kind'])+'</td><td>'+html.escape(h['note'])+'</td><td><select data-id="'+h['id']+'"><option value="pending">Bekliyor</option><option value="approved">Görüntü ipucunu onayla</option><option value="rejected">Reddet</option></select></td></tr>')
    digest=json.dumps(review['source_video_sha256'])
    return """<!doctype html><html lang="tr"><meta charset="utf-8"><title>Görüntü işaretleri incelemesi</title><style>body{font:15px system-ui;background:#101827;color:#e5edf8;max-width:1050px;margin:30px auto;padding:15px}table{width:100%;border-collapse:collapse}td,th{padding:10px;border-bottom:1px solid #40506a}select,button{padding:8px}p{line-height:1.5}</style><h1>Görüntü ipuçları</h1><p>Onay, yalnızca görüntüdeki işareti onaylar. Fiziksel duvar, kapı, oda veya ölçü doğrulanmış olmaz. Krokiye otomatik aktarım yapılmaz.</p><button id="save">Kararları kaydet</button><table><tr><th>Kimlik</th><th>Kare</th><th>Tür</th><th>Not</th><th>Karar</th></tr>""" + ''.join(rows) + """</table><script>document.getElementById('save').onclick=()=>{const decisions=[...document.querySelectorAll('select')].map(s=>({id:s.dataset.id,decision:s.value}));const data={source_video_sha256:""" + digest + """,decisions};const blob=new Blob([JSON.stringify(data,null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='annotation_decisions.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}</script></html>"""

def run(analysis_path,annotations_path,output_dir,decisions_path=None):
    analysis=json.loads(Path(analysis_path).read_text(encoding="utf-8"))
    annotations=json.loads(Path(annotations_path).read_text(encoding="utf-8"))
    review=validate(analysis,annotations)
    if decisions_path:
        decisions=json.loads(Path(decisions_path).read_text(encoding="utf-8"))
        review=apply_decisions(review,decisions)
    output=Path(output_dir); output.mkdir(parents=True,exist_ok=True)
    (output/"annotation_review.json").write_text(json.dumps(review,ensure_ascii=False,indent=2),encoding="utf-8")
    (output/"annotation_review.html").write_text(review_page(review),encoding="utf-8")
    return review

if __name__=="__main__":
    p=argparse.ArgumentParser(description="Review image annotations without inferring a floor plan")
    p.add_argument("analysis_json"); p.add_argument("annotations_json")
    p.add_argument("--output",required=True); p.add_argument("--decisions")
    args=p.parse_args()
    result=run(args.analysis_json,args.annotations_json,args.output,args.decisions)
    print(json.dumps({"hints":len(result["hints"]),"floorplan_items":0}))
