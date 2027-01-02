# -*- coding: utf-8 -*-
"""Zyphere Design Studio (in-house, honest).

NOT Photoshop/Illustrator/diffusion. This is a real, inspectable design engine that:
- plans a design from a brief (reuses visual_designer semantic plan)
- builds an editable layered project (background/gradient/shape/text/image layers)
- renders PNG and exports SVG (vector shapes/text)
- saves project JSON so layers can be edited/regenerated
- learns simple preferences from critique scores (local history)

Limits: no diffusion model, no photoreal generation, no full Adobe feature parity.
"""
from __future__ import annotations
import os, json, time, math, random, hashlib, re
from typing import Any, Dict, List
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
MEDIA = os.path.join(ROOT, "media")
PROJECTS = os.path.join(MEDIA, "design_projects")
HISTORY = os.path.join(DATA, "design_studio_history.json")
LESSONS = os.path.join(DATA, "design_studio_lessons.json")
FONTS = (
    os.path.join(ROOT, "media", "fonts", "NotoSansThai.ttf"),
    r"C:\Windows\Fonts\Tahoma.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)

def _ensure():
    os.makedirs(DATA, exist_ok=True); os.makedirs(MEDIA, exist_ok=True); os.makedirs(PROJECTS, exist_ok=True)

def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f: d=json.load(f)
        return d if isinstance(d, type(default)) else default
    except Exception:
        return default

def _save(path, obj):
    _ensure()
    tmp=path+".tmp"
    with open(tmp,"w",encoding="utf-8") as f: json.dump(obj,f,ensure_ascii=False,indent=2)
    os.replace(tmp,path)

def _font(size, bold=False):
    for p in FONTS:
        try: return ImageFont.truetype(p, size)
        except Exception: pass
    return ImageFont.load_default()

def _clip(s,n): return re.sub(r"\s+"," ",str(s or "")).strip()[:n]

def _color(hex_or_rgb, alpha=255):
    if isinstance(hex_or_rgb,(list,tuple)):
        r,g,b = [max(0,min(255,int(x))) for x in (list(hex_or_rgb)+[0,0,0])[:3]]
        return (r,g,b,alpha)
    s=str(hex_or_rgb or "#888888").strip()
    if s.startswith("#") and len(s) in (4,7):
        if len(s)==4: s="#"+ "".join(ch*2 for ch in s[1:])
        return (int(s[1:3],16),int(s[3:5],16),int(s[5:7],16),alpha)
    return (136,136,136,alpha)

def _rgb(c): return _color(c)[:3]

def _uid(prefix="design"):
    return f"{prefix}_{int(time.time()*1000)}_{random.randint(100,999)}"

def _lerp(a,b,t): return int(a+(b-a)*t)

def _grad_rgba(size, c1, c2, direction="vertical"):
    w,h=size; base=Image.new("RGBA",size,(0,0,0,0)); px=base.load()
    c1=_rgb(c1); c2=_rgb(c2)
    for y in range(h):
        for x in range(w):
            t = (y/max(1,h-1)) if direction=="vertical" else (x/max(1,w-1))
            px[x,y]=(_lerp(c1[0],c2[0],t),_lerp(c1[1],c2[1],t),_lerp(c1[2],c2[2],t),255)
    return base

def _text_size(draw, text, font):
    try:
        b=draw.textbbox((0,0), text, font=font)
        return b[2]-b[0], b[3]-b[1]
    except Exception:
        return draw.textsize(text, font=font)

def _wrap(draw, text, font, max_w):
    words=str(text or "").replace("\n"," ").split()
    if not words:
        # Thai/no-space fallback
        s=str(text or ""); out=[]; cur=""
        for ch in s:
            t=cur+ch
            w,_=_text_size(draw,t,font)
            if w>max_w and cur: out.append(cur); cur=ch
            else: cur=t
        if cur: out.append(cur)
        return out or [""]
    lines=[]; cur=words[0]
    for w in words[1:]:
        t=cur+" "+w
        tw,_=_text_size(draw,t,font)
        if tw<=max_w: cur=t
        else: lines.append(cur); cur=w
    lines.append(cur); return lines

# ---------- project model ----------

def default_project(prompt:str, size=(1280,720), title=None, subtitle=None) -> Dict[str,Any]:
    w,h=size
    title = title or _clip(prompt, 48) or "Zyphere Design"
    subtitle = subtitle or "ออกแบบโดย Zyphere (in-house, editable layers)"
    pal = _palette_from_prompt(prompt)
    pid=_uid("proj")
    return {
        "ok": True,
        "id": pid,
        "name": title,
        "prompt": prompt,
        "size": {"w": w, "h": h},
        "version": 1,
        "engine": "zyphere_design_studio_v1",
        "honest_note": "In-house editable layered design (not Photoshop/Illustrator/diffusion).",
        "palette": pal,
        "layers": [
            {"id":"bg","name":"Background","type":"gradient","visible":True,"opacity":1.0,"blend":"normal",
             "x":0,"y":0,"w":w,"h":h,"color1":pal["bg1"],"color2":pal["bg2"],"direction":"vertical"},
            {"id":"glow","name":"Glow","type":"ellipse","visible":True,"opacity":0.35,"blend":"normal",
             "x":int(w*0.55),"y":int(-h*0.05),"w":int(w*0.55),"h":int(h*0.7),"fill":pal["accent"],"stroke":None,"stroke_w":0},
            {"id":"panel","name":"Panel","type":"rect","visible":True,"opacity":0.22,"blend":"normal",
             "x":int(w*0.06),"y":int(h*0.58),"w":int(w*0.88),"h":int(h*0.30),"radius":28,"fill":"#0b1220","stroke":pal["accent"],"stroke_w":2},
            {"id":"accentbar","name":"Accent Bar","type":"rect","visible":True,"opacity":0.9,"blend":"normal",
             "x":int(w*0.06),"y":int(h*0.56),"w":int(w*0.22),"h":10,"radius":8,"fill":pal["accent"],"stroke":None,"stroke_w":0},
            {"id":"title","name":"Title","type":"text","visible":True,"opacity":1.0,"blend":"normal",
             "x":int(w*0.09),"y":int(h*0.62),"text":title,"font_size":64,"color":"#F8FAFC","align":"left","max_width":int(w*0.8)},
            {"id":"subtitle","name":"Subtitle","type":"text","visible":True,"opacity":0.95,"blend":"normal",
             "x":int(w*0.09),"y":int(h*0.74),"text":subtitle,"font_size":34,"color":"#D6E3F3","align":"left","max_width":int(w*0.8)},
            {"id":"badge","name":"Badge","type":"text","visible":True,"opacity":0.9,"blend":"normal",
             "x":int(w*0.09),"y":int(h*0.10),"text":"ZYPHERE DESIGN","font_size":26,"color":pal["accent"],"align":"left","max_width":int(w*0.5)},
        ],
        "history": [{"t": int(time.time()), "action":"create","note":"auto-designed from prompt"}],
    }

def _palette_from_prompt(prompt:str):
    p=(prompt or "").lower()
    # simple semantic palettes; learned bias can override accent later
    if any(k in p for k in ["sea","ocean","น้ำ","ทะเล","ฟ้า","blue"]):
        return {"bg1":"#0b2742","bg2":"#134b7a","accent":"#7dd3fc","ink":"#e6f4ff"}
    if any(k in p for k in ["forest","ธรรมชาติ","เขียว","ป่า","nature","green"]):
        return {"bg1":"#102418","bg2":"#2f6b4f","accent":"#a7f3d0","ink":"#ecfdf5"}
    if any(k in p for k in ["warm","sun","sunset","อบอุ่น","ทอง","orange","ส้ม"]):
        return {"bg1":"#3a1d12","bg2":"#a4532a","accent":"#ffd38a","ink":"#fff7ed"}
    if any(k in p for k in ["luxury","ทองคำ","gold","black"]):
        return {"bg1":"#141414","bg2":"#2b2114","accent":"#f2cc6b","ink":"#fff8e1"}
    if any(k in p for k in ["cute","ชมพู","pink","pastel"]):
        return {"bg1":"#3a1f33","bg2":"#7a3e6a","accent":"#f9a8d4","ink":"#fff1f7"}
    return {"bg1":"#111827","bg2":"#334155","accent":"#7dd3fc","ink":"#f8fafc"}

# ---------- rendering ----------

def _draw_layer(canvas:Image.Image, layer:Dict[str,Any]):
    if not layer.get("visible", True): return
    t=layer.get("type")
    opacity=max(0.0,min(1.0,float(layer.get("opacity",1.0))))
    w,h=canvas.size
    x=int(layer.get("x",0)); y=int(layer.get("y",0))
    lw=int(layer.get("w",w)); lh=int(layer.get("h",h))
    ov=Image.new("RGBA", canvas.size, (0,0,0,0)); d=ImageDraw.Draw(ov,"RGBA")
    if t=="gradient":
        g=_grad_rgba((max(1,lw),max(1,lh)), layer.get("color1","#111"), layer.get("color2","#444"), layer.get("direction","vertical"))
        ov.alpha_composite(g,(x,y))
    elif t=="rect":
        fill=_color(layer.get("fill","#888"), int(255*opacity)) if layer.get("fill") else None
        stroke=_color(layer.get("stroke","#fff"),255) if layer.get("stroke") else None
        rad=int(layer.get("radius",0))
        box=[x,y,x+lw,y+lh]
        try: d.rounded_rectangle(box, radius=rad, fill=fill, outline=stroke, width=int(layer.get("stroke_w",0)))
        except Exception: d.rectangle(box, fill=fill, outline=stroke, width=int(layer.get("stroke_w",0)))
        # opacity already in fill; but keep uniform
        if opacity < 1.0 and fill is None:
            pass
    elif t=="ellipse":
        fill=_color(layer.get("fill","#888"), int(255*opacity)) if layer.get("fill") else None
        d.ellipse([x,y,x+lw,y+lh], fill=fill, outline=None)
        ov=ov.filter(ImageFilter.GaussianBlur(radius=max(0,int(min(w,h)*0.03))))
    elif t=="text":
        txt=str(layer.get("text") or "")
        font=_font(int(layer.get("font_size",36)))
        color=_color(layer.get("color","#fff"), int(255*opacity))
        maxw=int(layer.get("max_width", max(10, w-x-20)))
        lines=_wrap(d, txt, font, maxw)
        yy=y
        for ln in lines[:8]:
            tw,th=_text_size(d,ln,font)
            xx=x
            if layer.get("align")=="center": xx=x + (maxw-tw)//2
            elif layer.get("align")=="right": xx=x + (maxw-tw)
            # shadow
            d.text((xx+2,yy+2), ln, font=font, fill=(0,0,0,int(120*opacity)))
            d.text((xx,yy), ln, font=font, fill=color)
            yy += th + int(th*0.25)
    elif t=="image":
        path=layer.get("path")
        if path and os.path.exists(path):
            try:
                im=Image.open(path).convert("RGBA").resize((max(1,lw),max(1,lh)), Image.LANCZOS)
                if opacity<1.0:
                    a=im.split()[-1].point(lambda p:int(p*opacity)); im.putalpha(a)
                ov.alpha_composite(im,(x,y))
            except Exception:
                pass
    else:
        return
    # blend (simple)
    mode=str(layer.get("blend") or "normal").lower()
    if mode=="normal" or t=="text":
        canvas.alpha_composite(ov)
    else:
        # approximate by alpha composite (keeps honesty/simple)
        canvas.alpha_composite(ov)

def render_project(project:Dict[str,Any]) -> Image.Image:
    size=project.get("size") or {"w":1280,"h":720}
    w,h=int(size.get("w",1280)), int(size.get("h",720))
    canvas=Image.new("RGBA",(w,h),(20,24,28,255))
    for layer in project.get("layers") or []:
        try: _draw_layer(canvas, layer)
        except Exception: continue
    # gentle finish
    out=canvas.convert("RGB")
    out=ImageEnhance.Contrast(out).enhance(1.03)
    return out

# ---------- SVG export ----------

def _svg_escape(s):
    return str(s or "").replace("&","&amp;").replace("<","&lt;").replace(">","&gt;").replace('"',"&quot;")

def export_svg(project:Dict[str,Any]) -> str:
    size=project.get("size") or {"w":1280,"h":720}
    w,h=int(size.get("w",1280)), int(size.get("h",720))
    parts=[f'<?xml version="1.0" encoding="UTF-8"?>',
           f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
           f'<rect width="100%" height="100%" fill="#111827"/>']
    defs=[]; body=[]
    for i,layer in enumerate(project.get("layers") or []):
        if not layer.get("visible",True): continue
        t=layer.get("type"); op=max(0.0,min(1.0,float(layer.get("opacity",1.0))))
        x=int(layer.get("x",0)); y=int(layer.get("y",0)); lw=int(layer.get("w",w)); lh=int(layer.get("h",h))
        if t=="gradient":
            gid=f"g{i}"
            defs.append(f'<linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{_svg_escape(layer.get("color1","#111"))}"/><stop offset="100%" stop-color="{_svg_escape(layer.get("color2","#444"))}"/></linearGradient>')
            body.append(f'<rect x="{x}" y="{y}" width="{lw}" height="{lh}" fill="url(#{gid})" opacity="{op}"/>')
        elif t=="rect":
            fill=layer.get("fill") or "none"; stroke=layer.get("stroke") or "none"
            body.append(f'<rect x="{x}" y="{y}" rx="{int(layer.get("radius",0))}" width="{lw}" height="{lh}" fill="{_svg_escape(fill)}" stroke="{_svg_escape(stroke)}" stroke-width="{int(layer.get("stroke_w",0))}" opacity="{op}"/>')
        elif t=="ellipse":
            body.append(f'<ellipse cx="{x+lw//2}" cy="{y+lh//2}" rx="{lw//2}" ry="{lh//2}" fill="{_svg_escape(layer.get("fill","#888"))}" opacity="{op}"/>')
        elif t=="text":
            fs=int(layer.get("font_size",36)); fill=layer.get("color","#fff")
            # basic single-line/tspan wrap
            lines=_wrap(ImageDraw.Draw(Image.new("RGB",(10,10))), str(layer.get("text") or ""), _font(fs), int(layer.get("max_width", w-x-20)))
            yy=y+fs
            for ln in lines[:10]:
                body.append(f'<text x="{x}" y="{yy}" font-size="{fs}" fill="{_svg_escape(fill)}" opacity="{op}" font-family="Noto Sans Thai, Tahoma, DejaVu Sans, sans-serif">{_svg_escape(ln)}</text>')
                yy += int(fs*1.35)
        elif t=="image":
            # reference path only (local file); keeps SVG honest
            href=str(layer.get("path") or "")
            body.append(f'<!-- image layer { _svg_escape(layer.get("name")) } path={_svg_escape(href)} -->')
    if defs: parts.append("<defs>"+"".join(defs)+"</defs>")
    parts.extend(body)
    parts.append("</svg>")
    return "\n".join(parts)

# ---------- learn / critique (simple, real) ----------

def _critique(project:Dict[str,Any], img:Image.Image) -> Dict[str,Any]:
    # reuse measurable signals from visual_designer if available
    try:
        import visual_designer as vd
        # minimal plan proxy
        plan={"palette":{"light":(240,240,240),"ink":(20,20,20)},"light_pos":(0.66,0.25)}
        q=vd.critique_image(img, plan, [])
        return q
    except Exception:
        # fallback simple contrast metric
        g=img.convert("L").resize((96,54))
        px=list(g.getdata()); m=sum(px)/len(px)
        var=sum((p-m)**2 for p in px)/len(px); contrast=var**0.5
        score=max(0,min(100, contrast*1.6))
        return {"ok": score>=45, "score": round(score,2), "issues": [] if score>=45 else ["low-contrast"], "metrics":{"contrast":round(contrast,2)}}

def _learn(project:Dict[str,Any], quality:Dict[str,Any]):
    _ensure(); ls=_load(LESSONS, {"runs":0,"by_accent":{},"avg_score":0})
    accent=((project.get("palette") or {}).get("accent") or "").lower()
    runs=int(ls.get("runs") or 0)+1
    score=float(quality.get("score") or 0)
    ls["avg_score"]=round(((float(ls.get("avg_score") or 0)*(runs-1))+score)/runs,3)
    by=ls.get("by_accent") or {}
    rec=by.get(accent) or {"n":0,"avg":0}
    n=int(rec.get("n") or 0)+1
    rec["avg"]=round(((float(rec.get("avg") or 0)*(n-1))+score)/n,3); rec["n"]=n
    by[accent]=rec; ls["by_accent"]=by; ls["runs"]=runs; ls["last"]=int(time.time())
    _save(LESSONS, ls); return ls

# ---------- public API ----------

def create(prompt:str, size=(1280,720), title=None, subtitle=None, auto_learn=True) -> Dict[str,Any]:
    _ensure()
    project=default_project(prompt, size=size, title=title, subtitle=subtitle)
    # if visual_designer available, align palette/mood to its plan (self-thinking/analysis)
    plan=None
    try:
        import visual_designer as vd
        pr=vd.analyze_brief(prompt)
        plan={"setting":pr.get("setting"),"mood":pr.get("mood"),"palette":pr.get("palette"),"rationale":pr.get("rationale")}
        pal=pr.get("palette") or {}
        if pal:
            project["palette"]={"bg1": '#%02x%02x%02x' % tuple(pal.get("sky_top",(17,24,39))), "bg2": '#%02x%02x%02x' % tuple(pal.get("sky_horizon",(51,65,85))), "accent": '#%02x%02x%02x' % tuple(pal.get("light",(125,211,252))), "ink": '#%02x%02x%02x' % tuple(pal.get("ink",(248,250,252)))}
            for l in project["layers"]:
                if l["id"]=="bg": l["color1"],l["color2"]=project["palette"]["bg1"],project["palette"]["bg2"]
                if l["id"] in ("glow","accentbar"): l["fill"]=project["palette"]["accent"]
                if l["id"]=="panel": l["stroke"]=project["palette"]["accent"]
                if l["id"]=="badge": l["color"]=project["palette"]["accent"]
        project["analysis"]=plan
        project["history"].append({"t":int(time.time()),"action":"analyze","note":"semantic plan from visual_designer"})
    except Exception:
        plan=None
    img=render_project(project)
    quality=_critique(project,img)
    # auto-repair: boost contrast when weak
    if not quality.get("ok") or float(quality.get("score") or 0) < 55:
        img=ImageEnhance.Contrast(img).enhance(1.15)
        img=ImageEnhance.Color(img).enhance(1.08)
        quality2=_critique(project,img)
        if float(quality2.get("score") or 0) >= float(quality.get("score") or 0):
            quality=quality2
            project["history"].append({"t":int(time.time()),"action":"repair","note":"auto contrast/color repair"})
    # save artifacts
    safe=re.sub(r"[^a-zA-Z0-9ก-๙_-]+","_", _clip(prompt,24))[:24].strip("_") or "design"
    name=f"{safe}_{project['id']}.png"
    png_path=os.path.join(MEDIA, name)
    img.save(png_path)
    svg=export_svg(project)
    svg_name=f"{safe}_{project['id']}.svg"
    svg_path=os.path.join(MEDIA, svg_name)
    with open(svg_path,"w",encoding="utf-8") as f: f.write(svg)
    proj_path=os.path.join(PROJECTS, project["id"]+".json")
    project["outputs"]={"png":png_path,"png_name":name,"svg":svg_path,"svg_name":svg_name,"project":proj_path}
    project["quality"]=quality
    _save(proj_path, project)
    hist=_load(HISTORY, {"runs":[]})
    hist.setdefault("runs",[]).append({"t":int(time.time()),"id":project["id"],"prompt":_clip(prompt,160),"score":quality.get("score"),"png":name,"svg":svg_name})
    hist["runs"]=hist["runs"][-200:]; _save(HISTORY, hist)
    lessons=_learn(project,quality) if auto_learn else _load(LESSONS,{})
    return {"ok": True, "project": project, "quality": quality, "lessons": lessons,
            "file": png_path, "file_name": name, "url": "/media/"+name,
            "svg_file": svg_path, "svg_name": svg_name, "svg_url": "/media/"+svg_name,
            "project_file": proj_path, "project_id": project["id"],
            "layers": project.get("layers",[]), "editable": True,
            "engine": "zyphere_design_studio_v1", "generative_diffusion": False,
            "note": project["honest_note"]}

def load_project(project_id:str):
    _ensure(); path=os.path.join(PROJECTS, f"{project_id}.json")
    p=_load(path,{})
    return p if p else None

def update_project(project_id:str, patch:Dict[str,Any]) -> Dict[str,Any]:
    p=load_project(project_id)
    if not p: return {"ok":False,"error":"project not found"}
    # allow updating name/size/layers
    if isinstance(patch.get("name"), str): p["name"]=_clip(patch["name"],120)
    if isinstance(patch.get("layers"), list): p["layers"]=patch["layers"]
    if isinstance(patch.get("size"), dict):
        sz=p.get("size") or {}
        sz["w"]=int(patch["size"].get("w", sz.get("w",1280)))
        sz["h"]=int(patch["size"].get("h", sz.get("h",720)))
        p["size"]=sz
    p["version"]=int(p.get("version") or 1)+1
    p["history"].append({"t":int(time.time()),"action":"update","note":"manual/agent layer update"})
    img=render_project(p); quality=_critique(p,img)
    # overwrite outputs
    out=(p.get("outputs") or {})
    png=out.get("png") or os.path.join(MEDIA, f"{p['id']}.png")
    svg=out.get("svg") or os.path.join(MEDIA, f"{p['id']}.svg")
    img.save(png)
    with open(svg,"w",encoding="utf-8") as f: f.write(export_svg(p))
    p["quality"]=quality
    _save(os.path.join(PROJECTS,p["id"]+".json"), p)
    return {"ok":True,"project":p,"quality":quality,"url":"/media/"+os.path.basename(png),"svg_url":"/media/"+os.path.basename(svg)}

def status():
    _ensure()
    hist=_load(HISTORY,{"runs":[]}); ls=_load(LESSONS,{})
    return {"ok":True,"engine":"zyphere_design_studio_v1","generative_diffusion":False,
            "editable_layers":True,"svg_export":True,"png_export":True,
            "projects": len([x for x in os.listdir(PROJECTS) if x.endswith('.json')]) if os.path.isdir(PROJECTS) else 0,
            "runs": len(hist.get("runs") or []), "lessons": ls,
            "note":"In-house editable layered design (not Photoshop/Illustrator/diffusion)."}
