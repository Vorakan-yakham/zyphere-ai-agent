# -*- coding: utf-8 -*-
"""Zyphere in-house image compositor (Photoshop-like layer workflow, no external binary).

Features (real, local): multi-source image fetch (Openverse/Wikimedia), layers, blend modes,
opacity, resize/fit, crop, position, gradient overlays, text, color/blur/sharpen/grayscale/sepia,
shadow, vignette. Not Adobe Photoshop; this is an in-house compositor that follows similar commands.
"""
from __future__ import annotations
import os, re, io, json, time, math, hashlib, random
from typing import List, Dict, Any

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageEnhance, ImageOps

BASE = os.path.dirname(os.path.abspath(__file__))
MEDIA = os.path.join(BASE, "media")
UA = "ZyphereImageCompositor/1.0 (+local)"
W, H = 1600, 900

# ---------- utilities ----------

def _clip(s, n):
    return re.sub(r"\s+", " ", str(s or "")).strip()[:n]


def _font(size):
    for name in ("DejaVuSans.ttf", "arial.ttf", "Tahoma.ttf", "seguiui.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            pass
    return ImageFont.load_default()


def _download_image(url, path):
    if not re.match(r"^https?://", url or "", re.I):
        raise RuntimeError("bad image url")
    r = requests.get(url, headers={"User-Agent": UA, "Accept": "image/*"}, timeout=25, stream=True)
    r.raise_for_status()
    ctype = (r.headers.get("Content-Type") or "").lower()
    if "image" not in ctype and not re.search(r"\.(jpe?g|png|webp|gif|bmp)(\?|$)", url, re.I):
        raise RuntimeError("not an image")
    total = 0
    with open(path, "wb") as f:
        for chunk in r.iter_content(65536):
            if not chunk:
                continue
            total += len(chunk)
            if total > 20 * 1024 * 1024:
                raise RuntimeError("image too large")
            f.write(chunk)
    with Image.open(path) as im:
        im.verify()


def search_openverse(query, n=6):
    out = []
    try:
        r = requests.get("https://api.openverse.org/v1/images/", params={
            "q": query, "page_size": max(1, min(n, 20)), "license": "pdm,cc0,by,by-sa",
        }, headers={"User-Agent": UA}, timeout=20)
        r.raise_for_status()
        for it in (r.json().get("results") or [])[:n]:
            url = it.get("url") or it.get("thumbnail")
            if url:
                out.append({"url": url, "title": it.get("title") or query, "source": "Openverse",
                            "creator": it.get("creator") or "", "license": it.get("license") or "",
                            "page": it.get("foreign_landing_url") or ""})
    except Exception:
        pass
    return out


def search_wikimedia(query, n=6):
    out = []
    try:
        r = requests.get("https://commons.wikimedia.org/w/api.php", params={
            "action": "query", "generator": "search", "gsrsearch": query, "gsrlimit": max(1, min(n, 10)),
            "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 1600, "format": "json", "origin": "*",
        }, headers={"User-Agent": UA}, timeout=20)
        r.raise_for_status()
        pages = ((r.json().get("query") or {}).get("pages") or {})
        for _, p in pages.items():
            info = (p.get("imageinfo") or [{}])[0]
            url = info.get("thumburl") or info.get("url")
            if not url:
                continue
            meta = info.get("extmetadata") or {}
            def _m(k): return re.sub('<[^<]+?>', '', ((meta.get(k) or {}).get("value") or "")).strip()
            out.append({"url": url, "title": p.get("title") or query, "source": "Wikimedia Commons",
                        "creator": _m("Artist"), "license": _m("LicenseShortName"), "page": info.get("descriptionurl") or ""})
    except Exception:
        pass
    return out


def search_images(query, n=6):
    q = _clip(query, 140)
    out = []
    out.extend(search_openverse(q, n))
    if len(out) < n:
        out.extend(search_wikimedia(q, n))
    # dedupe
    seen=set(); uniq=[]
    for it in out:
        k=(it.get('url') or '').split('?')[0]
        if not k or k in seen: continue
        seen.add(k); uniq.append(it)
    return uniq[:n]


# ---------- blend modes ----------

def _blend_channel(base, top, mode):
    # base/top are float 0..1
    if mode == "multiply":
        return base * top
    if mode == "screen":
        return 1 - (1-base)*(1-top)
    if mode == "overlay":
        return (2*base*top) if base < 0.5 else (1 - 2*(1-base)*(1-top))
    if mode == "soft_light":
        return (1-2*top)*base*base + 2*top*base
    if mode == "darken":
        return min(base, top)
    if mode == "lighten":
        return max(base, top)
    return top


def blend_images(base_rgba: Image.Image, top_rgba: Image.Image, mode: str, opacity: float) -> Image.Image:
    mode = (mode or "normal").lower().strip()
    opacity = max(0.0, min(1.0, float(opacity)))
    base = base_rgba.convert("RGBA")
    top = top_rgba.convert("RGBA").resize(base.size, Image.LANCZOS)
    if mode in ("normal", ""):
        if opacity < 1:
            a = top.split()[-1].point(lambda x: int(x*opacity))
            top.putalpha(a)
        return Image.alpha_composite(base, top)
    # pixel blend for RGB, alpha composite
    b = list(base.convert("RGBA").split())
    t = list(top.convert("RGBA").split())
    br, bg, bb, ba = [ch.point(lambda x: x/255.0) for ch in b]
    tr, tg, tb, ta = [ch.point(lambda x: x/255.0) for ch in t]
    # apply per pixel via ImageMath-like manual loop is slow in pure python; use small-ish image (1600x900 ok)
    # optimize by using PIL point/convert approximation for common modes
    # fallback: use screen/multiply via ImageChops when possible
    from PIL import ImageChops
    b_rgb = base.convert("RGB")
    t_rgb = top.convert("RGB")
    if mode == "multiply":
        mixed = ImageChops.multiply(b_rgb, t_rgb)
    elif mode == "screen":
        mixed = ImageChops.screen(b_rgb, t_rgb)
    elif mode == "darken":
        mixed = ImageChops.darker(b_rgb, t_rgb)
    elif mode == "lighten":
        mixed = ImageChops.lighter(b_rgb, t_rgb)
    elif mode == "soft_light":
        mixed = ImageChops.soft_light(b_rgb, t_rgb)
    elif mode == "overlay":
        mixed = ImageChops.overlay(b_rgb, t_rgb)
    else:
        mixed = t_rgb
    mixed = mixed.convert("RGBA")
    # opacity by alpha mask
    alpha = top.split()[-1].point(lambda x: int(x*opacity))
    base.paste(mixed, (0,0), alpha)
    return base


# ---------- parse prompt into plan ----------

def parse_plan(prompt: str) -> Dict[str, Any]:
    t = str(prompt or "").strip()
    tl = t.lower()
    # keywords for image search
    # remove common command words
    junk = r"(สร้างภาพ|แต่งภาพ|ออกแบบ|แบบ|ให้|เหมือน|photoshop|โฟโต้ช็อป|เลเยอร์|layer|รวมภาพ|คอมโพสิต|composite|วาง|เอา|มา|กับ|และ|พื้นหลัง|ฉาก|สวยๆ|สวย|หน่อย|ครับ|ค่ะ|please|make|create|image|photo|picture)"
    kw = re.sub(junk, " ", tl, flags=re.I)
    kw = re.sub(r"[^\wก-๙\s-]", " ", kw)
    parts = [p for p in re.split(r"\s+", kw) if len(p) > 1]
    # also split by comma/thai separators
    for sep in [",", "/", "|", "+", "และ", "กับ"]:
        if sep in t:
            parts += [p.strip() for p in re.split(re.escape(sep), t) if len(p.strip()) > 1]
    # unique keep order
    seen=set(); keys=[]
    for p in parts:
        p=p.strip()
        if len(p) < 2: continue
        k=p.lower()
        if k in seen: continue
        seen.add(k); keys.append(p)
    if not keys:
        keys = [t[:60] or "landscape"]
    queries = keys[:4]
    blend = "overlay" if any(x in tl for x in ["overlay","ซ้อน","นุ่ม"]) else (
        "screen" if any(x in tl for x in ["screen","สว่าง","glow","เรือง"]) else (
        "multiply" if any(x in tl for x in ["multiply","เข้ม","มืด"]) else "soft_light"))
    want_text = t
    # style
    mood = "warm" if any(x in tl for x in ["อบอุ่น","warm","sunset","ทอง"]) else ("cool" if any(x in tl for x in ["เย็น","cool","blue","ทะเล","night"]) else "cinematic")
    return {"prompt": t, "queries": queries, "blend": blend, "mood": mood, "title": t[:90]}


# ---------- layer effects ----------

def apply_effect(img: Image.Image, name: str, value: float = 1.0) -> Image.Image:
    name = (name or "").lower()
    if name == "blur":
        return img.filter(ImageFilter.GaussianBlur(radius=max(0, value)))
    if name == "sharpen":
        return img.filter(ImageFilter.UnsharpMask(radius=2, percent=int(120*value), threshold=3))
    if name == "grayscale":
        return ImageOps.grayscale(img).convert("RGB")
    if name == "sepia":
        g = ImageOps.grayscale(img)
        return ImageOps.colorize(g, "#2b1d0e", "#f0d9b5").convert("RGB")
    if name == "contrast":
        return ImageEnhance.Contrast(img).enhance(value)
    if name == "brightness":
        return ImageEnhance.Brightness(img).enhance(value)
    if name == "color":
        return ImageEnhance.Color(img).enhance(value)
    return img


def gradient_overlay(size, mood="cinematic"):
    w,h=size
    ov = Image.new("RGBA", size, (0,0,0,0))
    d = ImageDraw.Draw(ov)
    top = (10,16,30,40) if mood=="cool" else ((40,20,10,35) if mood=="warm" else (10,10,14,30))
    bot = (0,0,0,170)
    for y in range(h):
        t=y/max(1,h-1)
        r=int(top[0]*(1-t)+bot[0]*t); g=int(top[1]*(1-t)+bot[1]*t); b=int(top[2]*(1-t)+bot[2]*t); a=int(top[3]*(1-t)+bot[3]*t)
        d.line((0,y,w,y), fill=(r,g,b,a))
    return ov


def vignette(size, strength=140):
    w,h=size
    ov = Image.new("RGBA", size, (0,0,0,0))
    d = ImageDraw.Draw(ov)
    cx,cy=w/2,h/2
    maxr = math.hypot(cx,cy)
    # radial via concentric ellipses
    steps=80
    for i in range(steps):
        t=i/steps
        a=int(strength*(t**2))
        x0=int(-cx*t*0.35); y0=int(-cy*t*0.35); x1=int(w+cx*t*0.35); y1=int(h+cy*t*0.35)
        d.ellipse([x0,y0,x1,y1], outline=(0,0,0,a))
    # solid corners overlay
    ov2 = Image.new("L", size, 0)
    dd = ImageDraw.Draw(ov2)
    dd.ellipse([-int(w*0.15), -int(h*0.15), int(w*1.15), int(h*1.15)], fill=255)
    ov2 = ImageOps.invert(ov2).filter(ImageFilter.GaussianBlur(radius=int(min(w,h)*0.08)))
    black = Image.new("RGBA", size, (0,0,0,strength))
    base = Image.new("RGBA", size, (0,0,0,0))
    base.paste(black, (0,0), ov2)
    return Image.alpha_composite(ov, base)


# ---------- compositor ----------

def compose(prompt: str, n_sources: int = 4, size=(1600,900)) -> Dict[str, Any]:
    plan = parse_plan(prompt)
    os.makedirs(MEDIA, exist_ok=True)
    W,H = size
    canvas = Image.new("RGBA", (W,H), (20,24,28,255))
    layers_meta = []
    credits = []

    # Layer 1+: source images
    images = []
    for q in plan["queries"]:
        for it in search_images(q, 3):
            url = it.get("url")
            if not url: continue
            tmp = os.path.join(MEDIA, f"_src_{hashlib.md5(url.encode()).hexdigest()[:10]}.img")
            try:
                if not os.path.exists(tmp):
                    _download_image(url, tmp)
                with Image.open(tmp) as im:
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    images.append((im.copy(), it))
                if len(images) >= n_sources: break
            except Exception:
                continue
        if len(images) >= n_sources: break

    # fallback generated background if no sources
    if not images:
        try:
            import own_image_lab as oil
            g = oil.generate(prompt, apply=True)
            gf = str((g or {}).get("file") or "")
            if gf and os.path.exists(gf):
                with Image.open(gf) as im:
                    images.append((im.convert("RGB").copy(), {"source":"own_image_lab","title":prompt,"url":"","license":"generated","creator":"Zyphere"}))
        except Exception:
            pass

    rnd = random.Random(int(hashlib.md5((prompt+str(time.time())).encode()).hexdigest()[:8],16))

    if images:
        # background = first image cover
        bg = ImageOps.fit(images[0][0], (W,H), method=Image.LANCZOS)
        bg = apply_effect(bg, "color", 1.1)
        bg = apply_effect(bg, "contrast", 1.08)
        canvas = bg.convert("RGBA")
        layers_meta.append({"name":"Background","source":images[0][1].get("source"),"mode":"normal","opacity":1.0,"query":plan["queries"][0]})
        credits.append(images[0][1])

        # additional layers
        positions = [(0,0,W,H), (int(W*0.45), int(H*0.05), int(W*0.52), int(H*0.7)), (int(W*0.05), int(H*0.45), int(W*0.45), int(H*0.5)), (int(W*0.25), int(H*0.15), int(W*0.5), int(H*0.6))]
        modes = [plan["blend"], "screen", "soft_light", "overlay"]
        for idx, (im, meta) in enumerate(images[1:], start=1):
            mode = modes[idx % len(modes)]
            opacity = [0.55, 0.35, 0.42, 0.3][(idx-1) % 4]
            x,y,tw,th = positions[idx % len(positions)]
            layer = ImageOps.fit(im, (max(50,tw), max(50,th)), method=Image.LANCZOS).convert("RGBA")
            # feather mask
            mask = Image.new("L", layer.size, 0)
            md = ImageDraw.Draw(mask)
            pad = int(min(layer.size)*0.08)
            md.rounded_rectangle([pad,pad,layer.size[0]-pad,layer.size[1]-pad], radius=int(min(layer.size)*0.08), fill=255)
            mask = mask.filter(ImageFilter.GaussianBlur(radius=int(min(layer.size)*0.06)))
            layer.putalpha(mask)
            # place onto transparent full layer
            full = Image.new("RGBA", (W,H), (0,0,0,0))
            # clamp
            x=max(-100,min(W-50,x)); y=max(-100,min(H-50,y))
            full.paste(layer, (x,y), layer)
            # optional effect
            if idx % 2 == 0:
                full = full.filter(ImageFilter.GaussianBlur(radius=0))
            else:
                # slight color pop
                rgb = apply_effect(full.convert("RGB"), "color", 1.2).convert("RGBA")
                rgb.putalpha(full.split()[-1])
                full = rgb
            canvas = blend_images(canvas, full, mode, opacity)
            layers_meta.append({"name":f"Layer {idx+1}","source":meta.get("source"),"mode":mode,"opacity":opacity,"query":plan["queries"][min(idx,len(plan['queries'])-1)]})
            credits.append(meta)
    else:
        # pure generated fallback
        d=ImageDraw.Draw(canvas)
        for y in range(H):
            t=y/max(1,H-1)
            d.line((0,y,W,y), fill=(int(15+20*t),int(30+40*(1-t)),int(50+60*t),255))
        layers_meta.append({"name":"Background","source":"generated","mode":"normal","opacity":1.0})

    # adjustment layers
    canvas = apply_effect(canvas.convert("RGB"), "contrast", 1.08).convert("RGBA")
    canvas = apply_effect(canvas.convert("RGB"), "color", 1.08).convert("RGBA")
    layers_meta.append({"name":"Adjustment: Contrast/Color","source":"in-house","mode":"normal","opacity":1.0})
    canvas = Image.alpha_composite(canvas, gradient_overlay((W,H), plan["mood"]))
    layers_meta.append({"name":"Gradient Overlay","source":"in-house","mode":"normal","opacity":0.45})
    canvas = Image.alpha_composite(canvas, vignette((W,H), 120))
    layers_meta.append({"name":"Vignette","source":"in-house","mode":"multiply","opacity":0.35})

    # text layer
    d = ImageDraw.Draw(canvas)
    title = plan["title"]
    f1 = _font(64); f2=_font(28)
    pad=60
    # text shadow
    lines = []
    words = title.split()
    line=""
    for w in words:
        test=(line+" "+w).strip()
        if d.textlength(test, font=f1) <= W - pad*2:
            line=test
        else:
            if line: lines.append(line)
            line=w
    if line: lines.append(line)
    lines = lines[:3] or [title[:40]]
    y = H - pad - len(lines)*74 - 34
    # backdrop
    d.rectangle([pad-18, y-18, W-pad+18, H-pad+18], fill=(0,0,0,90))
    for i,ln in enumerate(lines):
        d.text((pad+2, y+i*74+2), ln, font=f1, fill=(0,0,0,180))
        d.text((pad, y+i*74), ln, font=f1, fill=(245,248,255,255))
    d.text((pad, H-pad-28), "Zyphere Compositor • multi-source layers • in-house (not Adobe Photoshop)", font=f2, fill=(180,220,235,230))
    layers_meta.append({"name":"Text","source":"in-house","mode":"normal","opacity":1.0})

    # save
    safe = re.sub(r"[^a-zA-Z0-9ก-๙_-]+","_", prompt)[:40].strip("_") or "composite"
    name = f"composite_{safe}_{int(time.time()*1000)%100000000}.jpg"
    out = os.path.join(MEDIA, name)
    canvas.convert("RGB").save(out, "JPEG", quality=92)
    manifest = {
        "prompt": prompt, "plan": plan, "layers": layers_meta, "credits": credits,
        "file": out, "engine": "zyphere_compositor_v1",
        "note": "In-house Photoshop-like layer compositor (not Adobe Photoshop). Uses web image sources with attribution when available."
    }
    with open(out+".json","w",encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    return {"ok": True, "file": out, "file_name": name, "url": "/media/"+name, "layers": layers_meta, "credits": credits, "plan": plan, "engine": "zyphere_compositor_v1"}
