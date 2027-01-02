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

def default_project(prompt:str, size=(1280,720), title=None, subtitle=None, template=None) -> Dict[str,Any]:
    tpl = template or _detect_template(prompt)
    if tpl in TEMPLATES and (size == (1280,720) or not size):
        size = TEMPLATES[tpl]["size"]
    w,h=size
    title = title or _clip(prompt, 48) or "Zyphere Design"
    subtitle = subtitle or "ออกแบบโดย Zyphere (in-house, editable layers)"
    pal = _palette_from_prompt(prompt)
    pid=_uid("proj")
    # template-specific layout
    if tpl == "logo":
        layers = [
            {"id":"bg","name":"Background","type":"gradient","visible":True,"opacity":1.0,"blend":"normal","x":0,"y":0,"w":w,"h":h,"color1":pal["bg1"],"color2":pal["bg2"],"direction":"vertical"},
            {"id":"glow","name":"Glow","type":"ellipse","visible":True,"opacity":0.25,"blend":"normal","x":int(w*0.2),"y":int(h*0.18),"w":int(w*0.6),"h":int(w*0.6),"fill":pal["accent"],"stroke":None,"stroke_w":0},
            {"id":"mark","name":"Mark","type":"ellipse","visible":True,"opacity":0.18,"blend":"normal","x":int(w*0.35),"y":int(h*0.18),"w":int(w*0.30),"h":int(w*0.30),"fill":"#ffffff","stroke":pal["accent"],"stroke_w":4},
            {"id":"title","name":"Title","type":"text","visible":True,"opacity":1.0,"blend":"normal","x":int(w*0.1),"y":int(h*0.56),"text":title,"font_size":92,"color":"#F8FAFC","align":"center","max_width":int(w*0.8)},
            {"id":"subtitle","name":"Subtitle","type":"text","visible":True,"opacity":0.92,"blend":"normal","x":int(w*0.15),"y":int(h*0.72),"text":subtitle,"font_size":34,"color":"#D6E3F3","align":"center","max_width":int(w*0.7)},
            {"id":"accentbar","name":"Accent Bar","type":"rect","visible":True,"opacity":0.9,"blend":"normal","x":int(w*0.38),"y":int(h*0.69),"w":int(w*0.24),"h":8,"radius":8,"fill":pal["accent"],"stroke":None,"stroke_w":0},
        ]
    elif tpl == "story":
        layers = [
            {"id":"bg","name":"Background","type":"gradient","visible":True,"opacity":1.0,"blend":"normal","x":0,"y":0,"w":w,"h":h,"color1":pal["bg1"],"color2":pal["bg2"],"direction":"vertical"},
            {"id":"glow","name":"Glow","type":"ellipse","visible":True,"opacity":0.30,"blend":"normal","x":int(w*0.1),"y":int(h*0.05),"w":int(w*0.9),"h":int(w*0.9),"fill":pal["accent"],"stroke":None,"stroke_w":0},
            {"id":"panel","name":"Panel","type":"rect","visible":True,"opacity":0.20,"blend":"normal","x":int(w*0.08),"y":int(h*0.62),"w":int(w*0.84),"h":int(h*0.24),"radius":36,"fill":"#0b1220","stroke":pal["accent"],"stroke_w":2},
            {"id":"badge","name":"Badge","type":"text","visible":True,"opacity":0.9,"blend":"normal","x":int(w*0.1),"y":int(h*0.10),"text":"ZYPHERE DESIGN","font_size":30,"color":pal["accent"],"align":"left","max_width":int(w*0.7)},
            {"id":"title","name":"Title","type":"text","visible":True,"opacity":1.0,"blend":"normal","x":int(w*0.12),"y":int(h*0.66),"text":title,"font_size":78,"color":"#F8FAFC","align":"left","max_width":int(w*0.76)},
            {"id":"subtitle","name":"Subtitle","type":"text","visible":True,"opacity":0.95,"blend":"normal","x":int(w*0.12),"y":int(h*0.78),"text":subtitle,"font_size":40,"color":"#D6E3F3","align":"left","max_width":int(w*0.76)},
        ]
    elif tpl == "banner":
        layers = [
            {"id":"bg","name":"Background","type":"gradient","visible":True,"opacity":1.0,"blend":"normal","x":0,"y":0,"w":w,"h":h,"color1":pal["bg1"],"color2":pal["bg2"],"direction":"horizontal"},
            {"id":"glow","name":"Glow","type":"ellipse","visible":True,"opacity":0.28,"blend":"normal","x":int(w*0.62),"y":int(-h*0.2),"w":int(h*1.2),"h":int(h*1.4),"fill":pal["accent"],"stroke":None,"stroke_w":0},
            {"id":"panel","name":"Panel","type":"rect","visible":True,"opacity":0.16,"blend":"normal","x":int(w*0.04),"y":int(h*0.16),"w":int(w*0.62),"h":int(h*0.68),"radius":28,"fill":"#0b1220","stroke":pal["accent"],"stroke_w":2},
            {"id":"accentbar","name":"Accent Bar","type":"rect","visible":True,"opacity":0.9,"blend":"normal","x":int(w*0.06),"y":int(h*0.22),"w":int(w*0.16),"h":10,"radius":8,"fill":pal["accent"],"stroke":None,"stroke_w":0},
            {"id":"title","name":"Title","type":"text","visible":True,"opacity":1.0,"blend":"normal","x":int(w*0.06),"y":int(h*0.32),"text":title,"font_size":72,"color":"#F8FAFC","align":"left","max_width":int(w*0.56)},
            {"id":"subtitle","name":"Subtitle","type":"text","visible":True,"opacity":0.95,"blend":"normal","x":int(w*0.06),"y":int(h*0.58),"text":subtitle,"font_size":34,"color":"#D6E3F3","align":"left","max_width":int(w*0.56)},
        ]
    else: # poster/square/thumbnail
        layers = [
            {"id":"bg","name":"Background","type":"gradient","visible":True,"opacity":1.0,"blend":"normal","x":0,"y":0,"w":w,"h":h,"color1":pal["bg1"],"color2":pal["bg2"],"direction":"vertical"},
            {"id":"glow","name":"Glow","type":"ellipse","visible":True,"opacity":0.35,"blend":"normal","x":int(w*0.55),"y":int(-h*0.05),"w":int(w*0.55),"h":int(h*0.7),"fill":pal["accent"],"stroke":None,"stroke_w":0},
            {"id":"panel","name":"Panel","type":"rect","visible":True,"opacity":0.22,"blend":"normal","x":int(w*0.06),"y":int(h*0.58),"w":int(w*0.88),"h":int(h*0.30),"radius":28,"fill":"#0b1220","stroke":pal["accent"],"stroke_w":2},
            {"id":"accentbar","name":"Accent Bar","type":"rect","visible":True,"opacity":0.9,"blend":"normal","x":int(w*0.06),"y":int(h*0.56),"w":int(w*0.22),"h":10,"radius":8,"fill":pal["accent"],"stroke":None,"stroke_w":0},
            {"id":"title","name":"Title","type":"text","visible":True,"opacity":1.0,"blend":"normal","x":int(w*0.09),"y":int(h*0.62),"text":title,"font_size":64 if h<=1080 else 84,"color":"#F8FAFC","align":"left","max_width":int(w*0.8)},
            {"id":"subtitle","name":"Subtitle","type":"text","visible":True,"opacity":0.95,"blend":"normal","x":int(w*0.09),"y":int(h*0.74),"text":subtitle,"font_size":34 if h<=1080 else 42,"color":"#D6E3F3","align":"left","max_width":int(w*0.8)},
            {"id":"badge","name":"Badge","type":"text","visible":True,"opacity":0.9,"blend":"normal","x":int(w*0.09),"y":int(h*0.10),"text":"ZYPHERE DESIGN","font_size":26,"color":pal["accent"],"align":"left","max_width":int(w*0.5)},
        ]
    return {
        "ok": True,
        "id": pid,
        "name": title,
        "prompt": prompt,
        "template": tpl,
        "size": {"w": w, "h": h},
        "version": 1,
        "engine": "zyphere_design_studio_v1",
        "honest_note": "In-house editable layered design (not Photoshop/Illustrator/diffusion).",
        "palette": pal,
        "layers": layers,
        "history": [{"t": int(time.time()), "action":"create","note":f"auto-designed from prompt (template={tpl})"}],
    }

TEMPLATES = {
    "poster": {"size":(1280,720),"name":"Poster"},
    "square": {"size":(1080,1080),"name":"Social Square"},
    "story": {"size":(1080,1920),"name":"Story/Reel"},
    "banner": {"size":(1600,600),"name":"Banner"},
    "logo": {"size":(1024,1024),"name":"Logo/Text Mark"},
    "thumbnail": {"size":(1280,720),"name":"Thumbnail"},
}

def _detect_template(prompt:str):
    p=(prompt or "").lower()
    if any(k in p for k in ["โลโก้","logo","wordmark","ตรา"]): return "logo"
    if any(k in p for k in ["story","reel","สตอรี่","รีล","แนวตั้ง"]): return "story"
    if any(k in p for k in ["แบนเนอร์","banner","ปกเว็บ","cover"]): return "banner"
    if any(k in p for k in ["โพสต์","instagram","square","1:1","จัตุรัส"]): return "square"
    if any(k in p for k in ["thumbnail","ปกคลิป","ยูทูบ","youtube"]): return "thumbnail"
    return "poster"


def _extract_palette_from_image(path_or_url:str):
    """Extract simple palette from local image/media path (in-house)."""
    try:
        path=str(path_or_url or "").strip()
        if not path: return None
        # allow /media/xxx
        if path.startswith('/media/'):
            path=os.path.join(MEDIA, path.split('/media/',1)[1])
        if path.startswith('media/'):
            path=os.path.join(ROOT, path.replace('/',os.sep))
        if not os.path.isabs(path):
            cand=os.path.join(MEDIA, os.path.basename(path))
            if os.path.exists(cand): path=cand
        if not os.path.exists(path): return None
        im=Image.open(path).convert('RGB').resize((64,64))
        px=list(im.getdata())
        # quantize by simple binning
        bins={}
        for r,g,b in px:
            k=((r//32),(g//32),(b//32))
            bins[k]=bins.get(k,0)+1
        top=sorted(bins.items(), key=lambda kv:-kv[1])[:5]
        cols=[(min(255,k[0]*32+16),min(255,k[1]*32+16),min(255,k[2]*32+16)) for k,_ in top]
        if not cols: return None
        def hx(c): return '#%02x%02x%02x' % c
        bg1=cols[0]; bg2=cols[1] if len(cols)>1 else cols[0]
        accent=cols[2] if len(cols)>2 else cols[-1]
        # ensure accent contrast
        lum=lambda c:0.299*c[0]+0.587*c[1]+0.114*c[2]
        if abs(lum(accent)-lum(bg1)) < 60 and len(cols)>3: accent=cols[3]
        ink='#f8fafc' if lum(bg1) < 140 else '#111827'
        return {"bg1":hx(bg1),"bg2":hx(bg2),"accent":hx(accent),"ink":ink,"source":"image"}
    except Exception:
        return None

def _palette_from_prompt(prompt:str):
    p=(prompt or "").lower()
    # simple semantic palettes; learned bias can override accent later
    if any(k in p for k in ["sea","ocean","น้ำ","ทะเล","ฟ้า","blue","cyan"]):
        return {"bg1":"#0b2742","bg2":"#134b7a","accent":"#7dd3fc","ink":"#e6f4ff"}
    if any(k in p for k in ["forest","ธรรมชาติ","เขียว","ป่า","nature","green"]):
        return {"bg1":"#102418","bg2":"#2f6b4f","accent":"#a7f3d0","ink":"#ecfdf5"}
    if any(k in p for k in ["warm","sun","sunset","อบอุ่น","ทอง","orange","ส้ม","coffee","กาแฟ","ครีม"]):
        return {"bg1":"#3a1d12","bg2":"#a4532a","accent":"#ffd38a","ink":"#fff7ed"}
    if any(k in p for k in ["luxury","ทองคำ","gold","black","พรีเมียม","หรู"]):
        return {"bg1":"#141414","bg2":"#2b2114","accent":"#f2cc6b","ink":"#fff8e1"}
    if any(k in p for k in ["cute","ชมพู","pink","pastel"]):
        return {"bg1":"#3a1f33","bg2":"#7a3e6a","accent":"#f9a8d4","ink":"#fff1f7"}
    if any(k in p for k in ["tech","cyber","neon","ai","อนาคต","ม่วง"]):
        return {"bg1":"#0f172a","bg2":"#312e81","accent":"#22d3ee","ink":"#e0f2fe"}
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

def create(prompt:str, size=(1280,720), title=None, subtitle=None, auto_learn=True, template=None, reference_image=None) -> Dict[str,Any]:
    _ensure()
    project=default_project(prompt, size=size, title=title, subtitle=subtitle, template=template)
    if reference_image:
        pal=_extract_palette_from_image(reference_image)
        if pal:
            project["palette"]=pal
            for l in project.get("layers",[]):
                if l.get("id")=="bg": l["color1"],l["color2"]=pal["bg1"],pal["bg2"]
                if l.get("id") in ("glow","accentbar"): l["fill"]=pal["accent"]
                if l.get("id")=="panel": l["stroke"]=pal["accent"]
                if l.get("id")=="badge" and l.get("type")=="text": l["color"]=pal["accent"]
            project["reference_image"]=str(reference_image)
            project["history"].append({"t":int(time.time()),"action":"reference_palette","note":"applied palette from reference image"})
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


def _find_layer(project, *ids):
    for lid in ids:
        for l in project.get("layers") or []:
            if str(l.get("id"))==lid or str(l.get("name","")).lower()==str(lid).lower():
                return l
    for lid in ids:
        ll=str(lid).lower()
        for l in project.get("layers") or []:
            if ll in str(l.get("name","")).lower() or ll in str(l.get("id","")).lower():
                return l
    return None

def _ensure_text_layer(project, role, default):
    layer=_find_layer(project, role)
    if layer: return layer
    w=int((project.get("size") or {}).get("w",1280)); h=int((project.get("size") or {}).get("h",720))
    layer={"id":role,"name":role.title(),"type":"text","visible":True,"opacity":1.0,"blend":"normal",
           "x":int(w*0.09),"y":int(h*(0.62 if role=="title" else 0.74)),
           "text":default,"font_size":64 if role=="title" else 34,"color":"#F8FAFC","align":"left","max_width":int(w*0.82)}
    project.setdefault("layers",[]).append(layer); return layer

def _parse_color(text):
    t=(text or "").lower()
    names={"แดง":"#dc2626","red":"#dc2626","น้ำเงิน":"#2563eb","ฟ้า":"#38bdf8","blue":"#2563eb","กรมท่า":"#1e3a8a","เขียว":"#16a34a","green":"#16a34a","เหลือง":"#facc15","yellow":"#facc15","ส้ม":"#f97316","orange":"#f97316","ชมพู":"#ec4899","pink":"#ec4899","ม่วง":"#7c3aed","purple":"#7c3aed","ดำ":"#111827","black":"#111827","ขาว":"#f8fafc","white":"#f8fafc","เทา":"#64748b","gray":"#64748b","grey":"#64748b","ทอง":"#d4af37","gold":"#d4af37","ครีม":"#f5e6c8","cream":"#f5e6c8","น้ำตาล":"#8b5e3c","brown":"#8b5e3c"}
    m=re.search(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})", text or "")
    if m: return m.group(0)
    for k,v in names.items():
        if k in t: return v
    return None

def _extract_quotes(text):
    pats=[r'"([^\"]+)"',r"'([^']+)'",r"“([^”]+)”",r"‘([^’]+)’",r"「([^」]+)」"]
    out=[]
    for ptn in pats: out.extend(re.findall(ptn, text or ""))
    return [o.strip() for o in out if o.strip()]

def _new_layer_id(project, base):
    ids={str(l.get("id")) for l in project.get("layers") or []}
    i=1; cand=f"{base}{i}"
    while cand in ids: i+=1; cand=f"{base}{i}"
    return cand

def interpret_instruction(project, instruction):
    """Rule-based in-house NL interpreter (Thai/EN). Returns planned actions."""
    ins=str(instruction or "").strip(); low=ins.lower(); actions=[]; quotes=_extract_quotes(ins); color=_parse_color(ins)
    m=re.search(r"(?:หัวข้อ|ชื่อเรื่อง|title)\s*(?:เป็น|คือ|:)?\s*(.+)", ins, re.I)
    if m:
        val=quotes[0] if quotes else m.group(1).strip().strip("\"'")
        actions.append({"op":"set_text","layer":"title","value":_clip(val,120)})
    m=re.search(r"(?:ซับไตเติล|คำบรรยาย|subtitle|description)\s*(?:เป็น|คือ|:)\s*(.+)", ins, re.I)
    if m:
        val=quotes[1] if (len(quotes)>1 and "title" in low) else (quotes[0] if quotes else m.group(1).strip().strip("\"'"))
        if val.lower() not in ("ลง","ขึ้น","ซ้าย","ขวา","left","right","up","down"):
            actions.append({"op":"set_text","layer":"subtitle","value":_clip(val,180)})
    if not actions and quotes and any(k in low for k in ["เปลี่ยนข้อความ","แก้ข้อความ","ข้อความ"]):
        actions.append({"op":"set_text","layer":"title","value":_clip(quotes[0],120)})
        if len(quotes)>1: actions.append({"op":"set_text","layer":"subtitle","value":_clip(quotes[1],180)})
    if any(k in low for k in ["เพิ่มข้อความ","ใส่ข้อความ","add text","เพิ่มคำว่า","เพิ่มกล่องข้อความ"]):
        # prefer a quote that was not used as title/subtitle
        used={str(a.get("value")) for a in actions if a.get("op")=="set_text"}
        cand=[q for q in quotes if q not in used]
        val=cand[0] if cand else ("" if quotes else _clip(re.sub(r".*(เพิ่มข้อความ|ใส่ข้อความ|add text|เพิ่มคำว่า|เพิ่มกล่องข้อความ)","",ins,flags=re.I).strip(" :"), 120))
        if val: actions.append({"op":"add_text","value":val,"color":color or "#F8FAFC"})
    if any(k in low for k in ["พื้นหลัง","background","ฉากหลัง"]):
        if color: actions.append({"op":"set_bg","color1":color,"color2":color})
        if any(k in low for k in ["เข้ม","dark"]): actions.append({"op":"theme","name":"dark"})
        if any(k in low for k in ["อ่อน","สว่าง","light","pastel"]): actions.append({"op":"theme","name":"light"})
    if any(k in low for k in ["โทนอบอุ่น","warm"]): actions.append({"op":"theme","name":"warm"})
    if any(k in low for k in ["โทนเย็น","cool"]): actions.append({"op":"theme","name":"cool"})
    if any(k in low for k in ["ธรรมชาติ","nature","เขียว"]): actions.append({"op":"theme","name":"nature"})
    if any(k in low for k in ["luxury","หรูหรา","พรีเมียม","premium"]): actions.append({"op":"theme","name":"luxury"})
    if color and any(k in low for k in ["สีหัวข้อ","title color","สีตัวอักษร","text color"]): actions.append({"op":"set_color","layer":"title","color":color})
    if color and any(k in low for k in ["สี accent","accent","สีปุ่ม","สีแถบ","สีไฮไลต์"]): actions.append({"op":"set_accent","color":color})
    if any(k in low for k in ["ขยายหัวข้อ","ใหญ่ขึ้น","bigger","increase title"]): actions.append({"op":"resize_text","layer":"title","delta":8})
    if any(k in low for k in ["เล็กลง","smaller","reduce title"]): actions.append({"op":"resize_text","layer":"title","delta":-8})
    if any(k in low for k in ["ขึ้น","move up"]): actions.append({"op":"move","layer":"subtitle" if "ซับ" in low else "title","dy":-20})
    if any(k in low for k in ["ลง","move down"]): actions.append({"op":"move","layer":"subtitle" if ("ซับ" in low or "subtitle" in low) else "title","dy":20})
    if any(k in low for k in ["ซ้าย","left"]): actions.append({"op":"move","layer":"title","dx":-20})
    if any(k in low for k in ["ขวา","right"]): actions.append({"op":"move","layer":"title","dx":20})
    if any(k in low for k in ["กลาง","center"]): actions.append({"op":"align","layer":"subtitle" if "ซับ" in low else "title","align":"center"})
    if any(k in low for k in ["เพิ่มสี่เหลี่ยม","เพิ่มกล่อง","add box","add rectangle","rectangle"]): actions.append({"op":"add_rect","color":color or ((project.get("palette") or {}).get("accent") or "#7dd3fc")})
    if any(k in low for k in ["เพิ่มวงกลม","add circle","circle","ellipse"]): actions.append({"op":"add_circle","color":color or ((project.get("palette") or {}).get("accent") or "#7dd3fc")})
    if any(k in low for k in ["ลบ badge","remove badge","ซ่อน badge"]): actions.append({"op":"hide","layer":"badge"})
    if any(k in low for k in ["ลบ panel","remove panel","ซ่อน panel"]): actions.append({"op":"hide","layer":"panel"})
    if any(k in low for k in ["แสดง badge","show badge"]): actions.append({"op":"show","layer":"badge"})
    if color and not actions: actions.append({"op":"set_accent","color":color})
    if not actions: actions.append({"op":"note","note":"no explicit edit rule matched; kept project unchanged (safe)"})
    return {"ok":True,"instruction":ins,"actions":actions,"engine":"rule_nl_interpreter_v1"}

def _auto_layout_repair(project):
    w=int((project.get("size") or {}).get("w",1280)); h=int((project.get("size") or {}).get("h",720))
    for l in project.get("layers") or []:
        if l.get("type")=="text":
            l["x"]=max(20,min(int(l.get("x",20)), w-40))
            l["y"]=max(20,min(int(l.get("y",20)), h-40))
            l["max_width"]=max(120,min(int(l.get("max_width", w-80)), w-int(l.get("x",20))-20))
            txt=str(l.get("text") or "")
            if len(txt)>80 and int(l.get("font_size",36))>42:
                l["font_size"]=max(24,int(l.get("font_size",36))-6)
    title=_find_layer(project,"title"); sub=_find_layer(project,"subtitle")
    if title and sub and int(sub.get("y",0)) <= int(title.get("y",0))+20:
        sub["y"]=int(title.get("y",0))+int(title.get("font_size",48))+24

def apply_instruction(project_id, instruction, patch=None):
    p=load_project(project_id)
    if not p: return {"ok":False,"error":"project not found"}
    plan=interpret_instruction(p, instruction)
    w=int((p.get("size") or {}).get("w",1280)); h=int((p.get("size") or {}).get("h",720))
    applied=[]
    for a in plan.get("actions") or []:
        op=a.get("op")
        if op=="set_text":
            val=str(a.get("value") or "").strip()
            if a.get("layer")=="subtitle" and val.lower() in ("ลง","ขึ้น","ซ้าย","ขวา","left","right","up","down"):
                continue
            l=_ensure_text_layer(p, a.get("layer","title"), ""); l["text"]=val; applied.append(a)
        elif op=="add_text":
            lid=_new_layer_id(p,"text")
            p.setdefault("layers",[]).append({"id":lid,"name":"Text "+lid[-1],"type":"text","visible":True,"opacity":1.0,"blend":"normal","x":int(w*0.09),"y":int(h*0.50),"text":str(a.get("value") or "Text"),"font_size":40,"color":a.get("color") or "#F8FAFC","align":"left","max_width":int(w*0.8)})
            applied.append(a)
        elif op=="set_bg":
            bg=_find_layer(p,"bg","background") or (p.get("layers") or [{}])[0]
            bg["type"]="gradient"; bg["color1"]=a.get("color1",bg.get("color1","#111827")); bg["color2"]=a.get("color2",bg.get("color2","#334155")); applied.append(a)
        elif op=="theme":
            name=a.get("name"); themes={"dark":("#0b1020","#1f2937","#93c5fd"),"light":("#f8fafc","#dbeafe","#2563eb"),"warm":("#3a1d12","#a4532a","#ffd38a"),"cool":("#0b2742","#134b7a","#7dd3fc"),"nature":("#102418","#2f6b4f","#a7f3d0"),"luxury":("#141414","#2b2114","#f2cc6b")}
            if name in themes:
                c1,c2,acc=themes[name]; bg=_find_layer(p,"bg","background")
                if bg: bg.update({"color1":c1,"color2":c2})
                for l in p.get("layers") or []:
                    if l.get("id") in ("accentbar","glow","badge") or l.get("name")=="Accent Bar": l["fill" if l.get("type")!="text" else "color"]=acc
                    if l.get("id")=="panel": l["stroke"]=acc
                p.setdefault("palette",{}).update({"bg1":c1,"bg2":c2,"accent":acc}); applied.append(a)
        elif op=="set_color":
            l=_find_layer(p,a.get("layer","title"));
            if l: l["color"]=a.get("color","#fff"); applied.append(a)
        elif op=="set_accent":
            acc=a.get("color","#7dd3fc")
            for l in p.get("layers") or []:
                if l.get("id") in ("accentbar","glow"): l["fill"]=acc
                if l.get("id")=="panel": l["stroke"]=acc
                if l.get("id")=="badge" and l.get("type")=="text": l["color"]=acc
            p.setdefault("palette",{})["accent"]=acc; applied.append(a)
        elif op=="resize_text":
            l=_ensure_text_layer(p,a.get("layer","title"),""); l["font_size"]=max(14,min(180,int(l.get("font_size",40))+int(a.get("delta",0)))); applied.append(a)
        elif op=="move":
            l=_find_layer(p,a.get("layer","title"))
            if l: l["x"]=int(l.get("x",0))+int(a.get("dx",0)); l["y"]=int(l.get("y",0))+int(a.get("dy",0)); applied.append(a)
        elif op=="align":
            l=_find_layer(p,a.get("layer","title"))
            if l: l["align"]=a.get("align","left")
            if l and a.get("align")=="center": l["x"]=int(w*0.1); l["max_width"]=int(w*0.8)
            applied.append(a)
        elif op=="add_rect":
            lid=_new_layer_id(p,"rect")
            p.setdefault("layers",[]).insert(max(1,len(p.get("layers") or [])-3), {"id":lid,"name":"Rectangle","type":"rect","visible":True,"opacity":0.35,"blend":"normal","x":int(w*0.68),"y":int(h*0.12),"w":int(w*0.22),"h":int(h*0.18),"radius":20,"fill":a.get("color","#7dd3fc"),"stroke":"#ffffff","stroke_w":0})
            applied.append(a)
        elif op=="add_circle":
            lid=_new_layer_id(p,"circle")
            p.setdefault("layers",[]).insert(max(1,len(p.get("layers") or [])-3), {"id":lid,"name":"Circle","type":"ellipse","visible":True,"opacity":0.35,"blend":"normal","x":int(w*0.72),"y":int(h*0.12),"w":int(w*0.16),"h":int(w*0.16),"fill":a.get("color","#7dd3fc"),"stroke":None,"stroke_w":0})
            applied.append(a)
        elif op in ("hide","show"):
            l=_find_layer(p,a.get("layer",""))
            if l: l["visible"]=(op=="show"); applied.append(a)
        elif op=="note": applied.append(a)
    if isinstance(patch, dict) and patch:
        merged=update_project(project_id, patch)
        if merged.get("ok"): p=merged["project"]
    p["history"].append({"t":int(time.time()),"action":"nl_edit","instruction":_clip(instruction,240),"applied":applied})
    _auto_layout_repair(p)
    img=render_project(p); quality=_critique(p,img)
    _learn(p, quality)
    out=(p.get("outputs") or {}); png=out.get("png") or os.path.join(MEDIA, f"{p['id']}.png"); svg=out.get("svg") or os.path.join(MEDIA, f"{p['id']}.svg")
    img.save(png)
    with open(svg,"w",encoding="utf-8") as f: f.write(export_svg(p))
    p["quality"]=quality; _save(os.path.join(PROJECTS,p["id"]+".json"), p)
    hist=_load(HISTORY,{"runs":[]}); hist.setdefault("runs",[]).append({"t":int(time.time()),"id":p["id"],"prompt":_clip(instruction,160),"score":quality.get("score"),"kind":"edit"}); hist["runs"]=hist["runs"][-200:]; _save(HISTORY,hist)
    return {"ok":True,"project":p,"project_id":p["id"],"applied":applied,"plan":plan,"quality":quality,
            "url":"/media/"+os.path.basename(png),"svg_url":"/media/"+os.path.basename(svg),
            "engine":"zyphere_design_studio_v1","editable":True,"generative_diffusion":False,
            "note":"แก้ไขเลเยอร์แบบในบ้านจากคำสั่งภาษาไทย/อังกฤษ (rule-based + critique) ไม่ใช่ diffusion"}

def status():
    _ensure()
    hist=_load(HISTORY,{"runs":[]}); ls=_load(LESSONS,{})
    return {"ok":True,"engine":"zyphere_design_studio_v1","generative_diffusion":False,
            "editable_layers":True,"svg_export":True,"png_export":True,
            "natural_language_edit":True,
            "templates": list(TEMPLATES.keys()),
            "projects": len([x for x in os.listdir(PROJECTS) if x.endswith('.json')]) if os.path.isdir(PROJECTS) else 0,
            "runs": len(hist.get("runs") or []), "lessons": ls,
            "note":"In-house editable layered design (not Photoshop/Illustrator/diffusion)."}

