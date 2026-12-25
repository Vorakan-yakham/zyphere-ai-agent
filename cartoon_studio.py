# -*- coding: utf-8 -*-
"""Zyphere Cartoon Studio (in-house). Heartwarming storybook cartoon scenes for video.

No diffusion / no external model weights; pure Pillow illustration + Thai-capable captions.
"""
from __future__ import annotations
import math, random, hashlib
from PIL import Image, ImageDraw, ImageFilter, ImageFont


def is_cartoon_request(text: str) -> bool:
    t = str(text or "").lower()
    return any(k in t for k in (
        "การ์ตูน", "cartoon", "anime", "อนิเมะ", "การ์ตูนซึ้ง", "แนวซึ้ง", "ซึ้ง",
        "นิทาน", "storybook", "วาดการ์ตูน", "คลิปการ์ตูน", "วิดีโอการ์ตูน", "วีดีโอการ์ตูน",
        "heartwarming", "touching", "อบอุ่นใจ", "กินใจ"
    ))


def heartwarming_script(topic: str, lang: str = "th", seconds: int = 24) -> dict:
    t = str(topic or "ความรักของครอบครัว").strip()[:140]
    if lang != "th":
        return {
            "title": t,
            "scenes": [
                {"title": "A quiet morning", "text": f"It began with a small moment about {t}, when the world felt gentle and slow.", "query": t},
                {"title": "A memory kept close", "text": f"Some memories of {t} stay with us, warm even on the hardest days.", "query": t},
                {"title": "A gentle hand", "text": f"Someone quietly stood beside us, and {t} suddenly felt a little lighter.", "query": t},
                {"title": "A warm tomorrow", "text": f"We carry {t} forward with gratitude, and share its warmth with someone else.", "query": t},
            ],
        }
    return {
        "title": t,
        "scenes": [
            {"title": "เช้าวันหนึ่ง", "text": f"เช้าวันเงียบ ๆ ที่มีเรื่องเล็ก ๆ เกี่ยวกับ{t} ทำให้หัวใจอุ่นขึ้นโดยไม่รู้ตัว", "query": t},
            {"title": "ความทรงจำที่เก็บไว้", "text": f"ทุกครั้งที่นึกถึง{t} ภาพเก่า ๆ ก็ยังดูอบอุ่น เหมือนมือที่เคยจูงเราเดินผ่านวันที่ยาก", "query": t},
            {"title": "คนที่อยู่ข้าง ๆ", "text": f"ไม่ต้องพูดมาก แค่มีใครสักคนยืนอยู่ข้าง ๆ ทำให้{t}กลายเป็นความรู้สึกที่เบาลง", "query": t},
            {"title": "พรุ่งนี้ที่อ่อนโยน", "text": f"เราจะเก็บ{t}ไว้ในใจ แล้วส่งความอบอุ่นนี้ต่อให้คนที่เรารักในวันข้างหน้า", "query": t},
        ],
    }


def _font(size, font_fn=None, bold=False):
    if font_fn:
        try:
            return font_fn(size, bold)
        except Exception:
            try:
                return font_fn(size)
            except Exception:
                pass
    for name in ("NotoSansThai-Bold.ttf" if bold else "NotoSansThai-Regular.ttf", "Tahoma.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            pass
    return ImageFont.load_default()


def _wrap(d, text, fnt, maxw):
    out, cur = [], ""
    for ch in str(text or ""):
        test = cur + ch
        try:
            w = d.textlength(test, font=fnt)
        except Exception:
            w = len(test) * 12
        if w > maxw and cur:
            out.append(cur)
            cur = ch
        else:
            cur = test
    if cur:
        out.append(cur)
    return out


def _sky(w, h, seed, mood="warm"):
    rnd = random.Random(seed)
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    if mood == "cool":
        top, mid, bot = (180, 214, 238), (226, 238, 246), (250, 240, 224)
    else:
        top, mid, bot = (248, 196, 160), (252, 226, 190), (255, 244, 222)
    for y in range(h):
        t = y / max(1, h - 1)
        if t < 0.6:
            u = t / 0.6
            c = tuple(int(top[k] * (1 - u) + mid[k] * u) for k in range(3))
        else:
            u = (t - 0.6) / 0.4
            c = tuple(int(mid[k] * (1 - u) + bot[k] * u) for k in range(3))
        d.line((0, y, w, y), fill=c)
    # warm sun + halo
    sx = int(w * (0.18 + rnd.random() * 0.62))
    sy = int(h * (0.16 + rnd.random() * 0.14))
    r = int(min(w, h) * 0.075)
    halo = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    for k in range(6, 0, -1):
        rr = r * (1 + k * 0.45)
        hd.ellipse([sx - rr, sy - rr, sx + rr, sy + rr], fill=(255, 236, 185, 18))
    hd.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(255, 246, 200, 245))
    im = Image.alpha_composite(im.convert("RGBA"), halo).convert("RGB")
    d = ImageDraw.Draw(im)
    # fluffy clouds
    for _ in range(4):
        cx = int(rnd.random() * w)
        cy = int(h * (0.08 + rnd.random() * 0.28))
        cs = int(min(w, h) * (0.035 + rnd.random() * 0.04))
        for dx, dy, sc in [(-cs, 0, 0.8), (0, -cs * 0.4, 1.1), (cs, 0, 0.85), (0, cs * 0.15, 1.0)]:
            rr = cs * sc
            d.ellipse([cx + dx - rr, cy + dy - rr, cx + dx + rr, cy + dy + rr], fill=(255, 252, 246))
    return im


def _hills_and_home(im, seed, mood="warm"):
    w, h = im.size
    rnd = random.Random(seed ^ 771)
    d = ImageDraw.Draw(im)
    hill_cols = [(176, 214, 162), (146, 194, 140), (118, 172, 122)] if mood == "warm" else [(168, 206, 196), (136, 190, 184), (112, 166, 164)]
    for layer, col in enumerate(hill_cols):
        base = int(h * (0.62 + layer * 0.09))
        amp = int(h * (0.06 - layer * 0.012))
        pts = [(0, h)]
        for x in range(0, w + 20, 20):
            y = base + int(math.sin(x / (w / (3.2 + layer)) + seed * 0.1 + layer) * amp)
            pts.append((x, y))
        pts.append((w, h))
        d.polygon(pts, fill=col)
    # cozy little house
    hx = int(w * (0.14 + rnd.random() * 0.15))
    hy = int(h * 0.60)
    hs = int(min(w, h) * 0.085)
    d.rectangle([hx, hy - hs, hx + hs * 1.5, hy + int(hs * 0.5)], fill=(255, 238, 210), outline=(140, 96, 72), width=3)
    d.polygon([(hx - int(hs * 0.2), hy - hs), (hx + int(hs * 0.75), hy - hs * 1.7), (hx + int(hs * 1.7), hy - hs)], fill=(214, 120, 96), outline=(140, 76, 62))
    d.rectangle([hx + int(hs * 0.55), hy - int(hs * 0.55), hx + int(hs * 0.95), hy + int(hs * 0.5)], fill=(166, 112, 78), outline=(120, 78, 56))
    d.rectangle([hx + int(hs * 0.1), hy - int(hs * 0.7), hx + int(hs * 0.4), hy - int(hs * 0.35)], fill=(255, 226, 140), outline=(140, 96, 72))
    # trees & flowers
    for _ in range(6):
        tx = int(w * (0.06 + rnd.random() * 0.88))
        ty = int(h * (0.66 + rnd.random() * 0.18))
        ts = int(min(w, h) * (0.03 + rnd.random() * 0.035))
        d.rectangle([tx - 4, ty, tx + 4, ty + ts], fill=(124, 86, 62))
        d.ellipse([tx - ts, ty - ts * 1.5, tx + ts, ty + ts * 0.4], fill=(112, 170, 112))
        d.ellipse([tx - ts * 0.7, ty - ts * 1.9, tx + ts * 0.6, ty - ts * 0.3], fill=(136, 192, 126))
    for _ in range(24):
        fx = int(rnd.random() * w)
        fy = int(h * (0.72 + rnd.random() * 0.22))
        fr = max(2, int(min(w, h) * 0.004))
        col = (255, 224, 120) if rnd.random() < 0.5 else (255, 170, 180)
        d.ellipse([fx - fr, fy - fr, fx + fr, fy + fr], fill=col)
    return im


def _characters(im, seed, idx=0):
    w, h = im.size
    rnd = random.Random(seed ^ (idx * 131 + 9))
    d = ImageDraw.Draw(im)
    cx = int(w * (0.58 + rnd.random() * 0.18))
    cy = int(h * 0.78)
    s = int(min(w, h) * 0.075)
    # two gentle figures side by side (adult + child) holding hands
    for k, (dx, sc, coat) in enumerate([(-s * 0.55, 1.0, (96, 132, 168)), (s * 0.55, 0.72, (226, 142, 120))]):
        x = cx + dx
        y = cy + (s * 0.35 if k == 1 else 0)
        rr = int(s * 0.34 * sc)
        d.ellipse([x - rr, y - s * 1.75 * sc - rr, x + rr, y - s * 1.75 * sc + rr], fill=(252, 214, 178), outline=(120, 84, 68), width=2)
        # hair
        d.pieslice([x - rr - 2, y - s * 1.75 * sc - rr - 2, x + rr + 2, y - s * 1.75 * sc + rr], 180, 360, fill=(94, 68, 58))
        d.polygon([(x - int(s * 0.45 * sc), y - s * 1.3 * sc), (x + int(s * 0.45 * sc), y - s * 1.3 * sc),
                   (x + int(s * 0.55 * sc), y), (x - int(s * 0.55 * sc), y)], fill=coat, outline=(100, 78, 68))
        # legs
        d.line([(x - int(s * 0.2 * sc), y), (x - int(s * 0.22 * sc), y + int(s * 0.45 * sc))], fill=(90, 72, 66), width=4)
        d.line([(x + int(s * 0.2 * sc), y), (x + int(s * 0.22 * sc), y + int(s * 0.45 * sc))], fill=(90, 72, 66), width=4)
    # holding hands line
    d.line([(cx - int(s * 0.15), cy - int(s * 0.55)), (cx + int(s * 0.15), cy - int(s * 0.38))], fill=(252, 214, 178), width=5)
    # little cat companion
    px = cx - int(s * 1.5)
    py = cy + int(s * 0.35)
    pr = int(s * 0.25)
    d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(250, 220, 170), outline=(120, 84, 68), width=2)
    d.polygon([(px - pr, py - pr // 2), (px - pr, py - pr * 1.8), (px - pr // 3, py - pr)], fill=(250, 220, 170))
    d.polygon([(px + pr, py - pr // 2), (px + pr, py - pr * 1.8), (px + pr // 3, py - pr)], fill=(250, 220, 170))
    # scene-specific gentle accent (butterflies / hearts / fireflies)
    for _ in range(5):
        ax = int(rnd.random() * w)
        ay = int(h * (0.25 + rnd.random() * 0.45))
        ar = max(3, int(min(w, h) * 0.008))
        if idx % 3 == 1:
            # little heart
            d.ellipse([ax - ar, ay - ar, ax + ar, ay + ar], fill=(255, 165, 175))
            d.ellipse([ax, ay - ar, ax + ar * 2, ay + ar], fill=(255, 165, 175))
            d.polygon([(ax - ar, ay), (ax + ar * 2, ay), (ax + ar // 2, ay + ar * 2)], fill=(255, 165, 175))
        else:
            d.ellipse([ax - ar, ay - ar, ax + ar, ay + ar], fill=(255, 246, 190))
    return im


def _caption(im, title, body, idx, total, font_fn=None, lang="th"):
    w, h = im.size
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    band_h = int(h * 0.30)
    d.rectangle([0, h - band_h, w, h], fill=(38, 26, 22, 155))
    # rounded frame
    d.rounded_rectangle([int(w * 0.025), int(h * 0.03), int(w * 0.975), int(h * 0.97)], radius=int(min(w, h) * 0.025), outline=(255, 246, 228, 150), width=3)
    im = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")
    d = ImageDraw.Draw(im)
    pad = int(w * 0.06)
    f_head = _font(int(min(w, h) * 0.045), font_fn, bold=True)
    f_body = _font(int(min(w, h) * 0.030), font_fn)
    f_small = _font(int(min(w, h) * 0.022), font_fn)
    d.text((pad, int(h * 0.045)), "ZYPHERE  •  CARTOON STUDIO", font=f_small, fill=(120, 72, 52))
    pill = f"{idx:02d} / {total:02d}"
    pw = int(d.textlength(pill, font=f_small)) + 26
    d.rounded_rectangle([w - pad - pw, int(h * 0.035), w - pad, int(h * 0.035) + 34], radius=17, fill=(255, 250, 240), outline=(180, 130, 100), width=2)
    d.text((w - pad - pw + 13, int(h * 0.035) + 6), pill, font=f_small, fill=(110, 70, 52))
    y = h - band_h + int(h * 0.025)
    for ln in _wrap(d, title or "", f_head, w - pad * 2)[:1]:
        d.text((pad + 2, y + 2), ln, font=f_head, fill=(40, 26, 20))
        d.text((pad, y), ln, font=f_head, fill=(255, 241, 210))
        y += int(h * 0.065)
    for ln in _wrap(d, body or "", f_body, w - pad * 2)[:2]:
        d.text((pad, y), ln, font=f_body, fill=(250, 240, 226))
        y += int(h * 0.048)
    return im


def render_scene(title, body, topic="", idx=1, total=4, size=(1280, 720), font_fn=None, mood="warm"):
    seed = int(hashlib.md5((str(title) + str(body) + str(topic) + str(idx) + str(topic)).encode("utf-8", errors="ignore")).hexdigest()[:8], 16)
    im = _sky(size[0], size[1], seed, mood)
    im = _hills_and_home(im, seed, mood)
    im = _characters(im, seed, idx)
    im = _caption(im, title, body, idx, total, font_fn=font_fn)
    return im


def render_title(title, subtitle="", size=(1280, 720), font_fn=None):
    seed = int(hashlib.md5(str(title or "Zyphere").encode("utf-8", errors="ignore")).hexdigest()[:8], 16) ^ 42
    im = _sky(size[0], size[1], seed, "warm")
    im = _hills_and_home(im, seed, "warm")
    im = _characters(im, seed, 0)
    w, h = im.size
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(ov).rectangle([0, int(h * 0.28), w, int(h * 0.70)], fill=(40, 26, 22, 120))
    im = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")
    d = ImageDraw.Draw(im)
    f1 = _font(int(min(w, h) * 0.072), font_fn, bold=True)
    f2 = _font(int(min(w, h) * 0.032), font_fn)
    lines = _wrap(d, str(title or "Zyphere"), f1, int(w * 0.84))[:3]
    y = int(h * 0.34)
    for ln in lines:
        d.text(((w - d.textlength(ln, font=f1)) // 2 + 3, y + 3), ln, font=f1, fill=(40, 26, 20))
        d.text(((w - d.textlength(ln, font=f1)) // 2, y), ln, font=f1, fill=(255, 245, 220))
        y += int(min(w, h) * 0.09)
    if subtitle:
        for ln in _wrap(d, subtitle, f2, int(w * 0.78))[:2]:
            d.text(((w - d.textlength(ln, font=f2)) // 2, y + 10), ln, font=f2, fill=(255, 232, 200))
            y += int(min(w, h) * 0.048)
    return im
