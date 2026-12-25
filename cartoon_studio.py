# -*- coding: utf-8 -*-
"""Zyphere Cartoon Studio (in-house) — storyboard-aware cartoon scene renderer.

Each scene is designed by visual_designer (plan -> critique -> repair -> learn)
with a different setting, camera and light, then finished with cartoon accents
and Thai/English storybook captions. No diffusion, no external model weights.
"""
from __future__ import annotations

import hashlib
import math
import random
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import visual_designer as vd


def is_cartoon_request(text: str) -> bool:
    t = str(text or "").lower()
    return any(k in t for k in (
        "การ์ตูน", "cartoon", "anime", "อนิเมะ", "แนวซึ้ง", "ซึ้ง",
        "นิทาน", "storybook", "วาดการ์ตูน", "คลิปการ์ตูน", "วิดีโอการ์ตูน", "วีดีโอการ์ตูน",
        "heartwarming", "touching", "อบอุ่นใจ", "กินใจ"
    ))


def heartwarming_script(topic: str, lang: str = "th", seconds: int = 24) -> dict:
    """Topic-aware four-beat story arc, each beat with its own visual brief."""
    t = str(topic or "ความรักของครอบครัว").strip()[:140]
    if lang != "th":
        return {
            "title": t,
            "scenes": [
                {"title": "A quiet beginning",
                 "text": f"It started with a small moment about {t}, when the world felt gentle and slow.",
                 "query": f"{t}, warm sunrise meadow, storybook", "setting": "meadow", "mood": "hopeful", "camera": "wide"},
                {"title": "A memory we keep",
                 "text": f"Some memories of {t} stay close, warm even on the more difficult days.",
                 "query": f"{t}, cosy home window light, storybook", "setting": "home", "mood": "tender", "camera": "medium"},
                {"title": "Walking through the rain",
                 "text": f"Someone quietly stayed beside us, and {t} suddenly felt a little lighter.",
                 "query": f"{t}, gentle rain town, warm lantern, storybook", "setting": "rain", "mood": "melancholy", "camera": "medium"},
                {"title": "A warm tomorrow",
                 "text": f"We carry {t} forward with gratitude, and pass its warmth to someone we love.",
                 "query": f"{t}, golden sunset sea, storybook", "setting": "sea", "mood": "tender", "camera": "wide"},
            ],
        }
    return {
        "title": t,
        "scenes": [
            {"title": "เช้าที่เงียบและอ่อนโยน",
             "text": f"เช้าวันหนึ่งที่เรื่องเล็ก ๆ เกี่ยวกับ{t} ทำให้หัวใจอุ่นขึ้นโดยไม่รู้ตัว",
             "query": f"{t} ทุ่งดอกไม้ยามเช้า การ์ตูนซึ้ง ๆ", "setting": "meadow", "mood": "hopeful", "camera": "wide"},
            {"title": "ความทรงจำในบ้านหลังน้อย",
             "text": f"ทุกครั้งที่นึกถึง{t} แสงไฟในบ้านและมือที่เคยจูงเราก็ยังอบอุ่นเหมือนเดิม",
             "query": f"{t} บ้านอบอุ่นแสงไฟหน้าต่าง การ์ตูนซึ้ง ๆ", "setting": "home", "mood": "tender", "camera": "medium"},
            {"title": "วันที่ฝนตกและมีคนอยู่ข้าง ๆ",
             "text": f"ไม่ต้องพูดมาก แค่มีใครสักคนเดินไปด้วยกัน ทำให้{t}กลายเป็นความรู้สึกที่เบาลง",
             "query": f"{t} ฝนตก โคมไฟอุ่น การ์ตูนซึ้ง ๆ", "setting": "rain", "mood": "melancholy", "camera": "medium"},
            {"title": "พรุ่งนี้ที่ส่งความอบอุ่นต่อ",
             "text": f"เราจะเก็บ{t}ไว้ในใจ แล้วส่งความอ่อนโยนนี้ต่อให้คนที่เรารักในวันข้างหน้า",
             "query": f"{t} ทะเลตะวันตก แสงทอง การ์ตูนซึ้ง ๆ", "setting": "sea", "mood": "tender", "camera": "wide"},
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
    return vd._font(size, bold=bold)


def _wrap(d, text, fnt, maxw):
    return vd._wrap(d, text, fnt, maxw)


def _accents(im, idx, total, seed, pal):
    """Gentle storybook accents that differ from scene to scene."""
    w, h = im.size
    rnd = random.Random(seed ^ (idx * 977))
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    for _ in range(9):
        x = rnd.uniform(0.05, 0.95) * w
        y = rnd.uniform(0.12, 0.66) * h
        r = min(w, h) * rnd.uniform(0.004, 0.011)
        if idx % 3 == 1:
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 172, 184, 120))
            d.ellipse([x, y - r, x + r * 2, y + r], fill=(255, 172, 184, 120))
            d.polygon([(x - r, y), (x + r * 2, y), (x + r * 0.5, y + r * 2)], fill=(255, 172, 184, 120))
        elif idx % 3 == 2:
            # soft petals / leaves
            d.ellipse([x - r, y - r * 0.55, x + r, y + r * 0.55], fill=(*pal["light"], 130))
        else:
            d.ellipse([x - r, y - r, x + r, y + r], fill=(*pal["light"], 145))
    return Image.alpha_composite(im.convert("RGBA"), ov.filter(ImageFilter.GaussianBlur(0.6))).convert("RGB")


def render_scene(title, body, topic="", idx=1, total=4, size=(1280, 720),
                 font_fn=None, mood="warm"):
    """Design one storyboard frame; returns (image, design_report)."""
    seed = int(hashlib.md5((str(title) + "|" + str(body) + "|" + str(topic) + "|" + str(idx)).encode("utf-8", "ignore")).hexdigest()[:8], 16)
    brief = " ".join(str(x or "") for x in (topic, title, body))[:220]
    override = {}
    # Vary the visual grammar across scenes instead of stamping one template
    overrides = [
        {"setting": "meadow", "mood": "hopeful", "camera": "wide", "focal_x": 0.33,
         "palette_rule": "warm-golden", "time": "sunrise"},
        {"setting": "home", "mood": "tender", "camera": "medium", "focal_x": 0.67,
         "palette_rule": "analogous", "time": "sunset"},
        {"setting": "rain", "mood": "melancholy", "camera": "medium", "focal_x": 0.33,
         "palette_rule": "split-complementary", "time": "rain"},
        {"setting": "sea", "mood": "tender", "camera": "wide", "focal_x": 0.67,
         "palette_rule": "warm-golden", "time": "sunset"},
    ]
    if 1 <= idx <= len(overrides):
        override = dict(overrides[idx - 1])
    if mood in ("tender", "warm"):
        override["mood"] = override.get("mood") or "tender"
    res = vd.design(brief, size=size, candidates=2,
                    caption={"title": title, "text": body}, total=total,
                    override=override, seed=seed + idx * 104729)
    im = _accents(res["image"], idx, total, seed, res["plan"]["palette"])
    report = {"quality": res["quality"], "plan": {k: res["plan"].get(k) for k in
              ("setting", "mood", "time", "camera", "palette_rule", "lighting", "rationale")},
              "candidates": res["candidates"], "selected": res["selected"]}
    return im, report


def render_title(title, subtitle="", size=(1280, 720), font_fn=None):
    """Design an opening title frame."""
    seed = int(hashlib.md5(("TITLE|" + str(title or "Zyphere")).encode("utf-8", "ignore")).hexdigest()[:8], 16) ^ 42
    res = vd.design(str(title or "Zyphere") + " อบอุ่น ซึ้ง บ้าน แสงเย็น", size=size,
                    candidates=2, override={"setting": "home", "mood": "tender",
                                            "camera": "wide", "time": "sunset"},
                    seed=seed)
    im = res["image"]
    w, h = im.size
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(ov, "RGBA").rounded_rectangle(
        [int(w * 0.10), int(h * 0.24), int(w * 0.90), int(h * 0.72)],
        radius=int(min(w, h) * 0.035), fill=(32, 22, 18, 145), outline=(255, 243, 220, 120), width=2)
    im = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")
    d = ImageDraw.Draw(im)
    f1 = _font(int(min(w, h) * 0.068), font_fn, bold=True)
    f2 = _font(int(min(w, h) * 0.032), font_fn)
    lines = _wrap(d, str(title or "Zyphere"), f1, int(w * 0.74))[:3]
    y = int(h * 0.30)
    for ln in lines:
        d.text(((w - d.textlength(ln, font=f1)) // 2 + 3, y + 3), ln, font=f1, fill=(40, 26, 20))
        d.text(((w - d.textlength(ln, font=f1)) // 2, y), ln, font=f1, fill=(255, 245, 220))
        y += int(min(w, h) * 0.085)
    if subtitle:
        for ln in _wrap(d, subtitle, f2, int(w * 0.72))[:2]:
            d.text(((w - d.textlength(ln, font=f2)) // 2, y + 10), ln, font=f2, fill=(255, 232, 200))
            y += int(min(w, h) * 0.048)
    return im
