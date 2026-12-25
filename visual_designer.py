# -*- coding: utf-8 -*-
"""Zyphere Visual Designer — in-house autonomous design/critique/revise loop.

This is NOT a diffusion model and does NOT copy external model weights.
It is an explicit, inspectable design process:

  1. analyze_brief()  -> semantic scene plan (setting, mood, harmony, light, shot,
                         focal point, palette, props) with written rationale
  2. render_plan()    -> layered painterly illustration (sky, atmosphere, depth,
                         light, setting props, expressive characters, finishing)
  3. critique_image() -> measurable pixel-level critique (contrast, dynamic range,
                         colour harmony, balance, detail, focal alignment, novelty)
  4. design()         -> generate several candidates, score them, repair weak ones,
                         keep the best, and record the scored outcome
  5. learn()          -> update real preference weights from scored history so the
                         next request chooses better settings/palettes/shots

Every artefact carries its plan, critique and revision history so the reasoning
is visible and honest.
"""
from __future__ import annotations

import colorsys
import hashlib
import json
import math
import os
import random
import time
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageStat

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
HISTORY_FILE = os.path.join(DATA, "visual_design_history.json")
LESSONS_FILE = os.path.join(DATA, "visual_design_lessons.json")
FONT_CANDIDATES = (
    os.path.join(ROOT, "media", "fonts", "NotoSansThai.ttf"),
    "NotoSansThai-Bold.ttf",
    "NotoSansThai-Regular.ttf",
    r"C:\Windows\Fonts\Tahoma.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)

# ---------------------------------------------------------------------------
# 01 Semantic brief analysis
# ---------------------------------------------------------------------------
LEXICON = {
    "setting": [
        ("sea", ("ทะเล", "ชายหาด", "คลื่น", "เกาะ", "sea", "ocean", "beach", "coast", "wave")),
        ("city", ("เมือง", "ตึก", "กรุงเทพ", "ถนน", "city", "urban", "skyline", "bangkok", "street")),
        ("forest", ("ป่า", "ต้นไม้", "ใบไม้", "forest", "woods", "jungle", "tree")),
        ("mountain", ("ภูเขา", "หุบเขา", "ยอดเขา", "mountain", "hill", "valley", "peak")),
        ("home", ("บ้าน", "ห้อง", "ครอบครัว", "หน้าต่าง", "home", "house", "room", "family", "window")),
        ("temple", ("วัด", "เจดีย์", "ศาลา", "พระพุทธ", "พระสงฆ์", "temple", "pagoda", "shrine", "monk", "buddhist")),
        ("space", ("อวกาศ", "ดาว", "จันทร์", "กาแล็กซี", "space", "moon", "star", "planet", "galaxy", "cosmos")),
        ("rain", ("ฝน", "พายุ", "ร่มฝน", "rain", "storm", "umbrella", "wet")),
        ("snow", ("หิมะ", "น้ำแข็ง", "หนาว", "snow", "ice", "winter")),
        ("meadow", ("ทุ่ง", "ดอกไม้", "สวน", "หญ้า", "meadow", "flower", "garden", "field", "grass")),
        ("desert", ("ทะเลทราย", "ทราย", "desert", "sand", "dune")),
        ("tech", ("เทคโนโลยี", "หุ่นยนต์", "ไซเบอร์", "ปัญญาประดิษฐ์", "ai", "robot", "cyber", "future", "machine")),
    ],
    "mood": [
        ("tender", ("ซึ้ง", "กินใจ", "อบอุ่น", "รัก", "แสงอาทิตย์", "heartwarming", "tender", "warm", "love", "golden", "sunset", "อบอุ่นใจ")),
        ("melancholy", ("เศร้า", "เหงา", "คิดถึง", "ฝน", "เงียบ", "melancholy", "sad", "lonely", "rain", "quiet")),
        ("hopeful", ("หวัง", "เช้า", "เริ่มต้น", "ใหม่", "sunrise", "morning", "hope", "hopeful", "new beginning")),
        ("majestic", ("ยิ่งใหญ่", "มหากาพย์", "อลังการ", "epic", "majestic", "grand", "awe")),
        ("mysterious", ("ลึกลับ", "มืด", "กลางคืน", "แสงจันทร์", "mystery", "night", "dark", "moonlight", "nocturne")),
        ("playful", ("สนุก", "สดใส", "ร่าเริง", "playful", "joy", "cheerful", "bright", "fun")),
        ("calm", ("สงบ", "ธรรมะ", "นั่งสมาธิ", "calm", "peace", "meditat", "serene", "zen")),
        ("bold", ("เข้ม", "แรง", "อนาคต", "bold", "energy", "vivid", "electric", "poster")),
    ],
    "time": [
        ("sunset", ("เย็น", "ตะวันตก", "sunset", "dusk", "golden hour", "พลบค่ำ")),
        ("sunrise", ("เช้า", "รุ่งอรุณ", "sunrise", "dawn", "morning")),
        ("night", ("คืน", "กลางคืน", "night", "midnight", "ดาว")),
        ("day", ("กลางวัน", "แดด", "day", "noon", "bright")),
        ("rain", ("ฝน", "rain", "storm")),
    ],
    "subject": [
        ("family", ("ครอบครัว", "แม่", "พ่อ", "ลูก", "ยาย", "ย่า", "ปู่", "family", "mother", "father", "child", "parent", "grandma")),
        ("couple", ("คนรัก", "แฟน", "คู่", "รัก", "couple", "lovers", "together")),
        ("friends", ("เพื่อน", "friends", "friend")),
        ("child", ("เด็ก", "child", "kid", "boy", "girl")),
        ("cat", ("แมว", "cat", "kitten")),
        ("dog", ("หมา", "สุนัข", "dog", "puppy")),
        ("book", ("หนังสือ", "อ่าน", "book", "reading", "story")),
        ("lantern", ("โคมไฟ", "ตะเกียง", "lantern", "lamp", "แสงไฟ")),
        ("robot", ("หุ่นยนต์", "robot", "android")),
        ("boat", ("เรือ", "boat", "ship", "สะพาน")),
        ("temple", ("วัด", "เจดีย์", "temple", "pagoda")),
    ],
    "style": [
        ("storybook", ("การ์ตูน", "นิทาน", "ซึ้ง", "cartoon", "storybook", "anime", "illustration", "วาด")),
        ("poster", ("โปสเตอร์", "ปก", "poster", "cover", "logo", "โลโก้")),
        ("minimal", ("มินิมอล", "เรียบ", "minimal", "simple", "clean")),
        ("cinematic", ("ภาพยนตร์", "ซีนีม่า", "cinematic", "film", "dramatic")),
    ],
}


def _hits(tl, pairs):
    out = []
    for name, keys in pairs:
        if any(k in tl for k in keys):
            out.append(name)
    return out


def _font(size, bold=False):
    for p in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            pass
    return ImageFont.load_default()


def _wrap(d, text, fnt, maxw):
    out, cur = [], ""
    for ch in str(text or ""):
        t = cur + ch
        try:
            w = d.textlength(t, font=fnt)
        except Exception:
            w = len(t) * 12
        if w > maxw and cur:
            out.append(cur)
            cur = ch
        else:
            cur = t
    if cur:
        out.append(cur)
    return out


def _load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else default
    except Exception:
        return default


def history():
    return _load_json(HISTORY_FILE, {"runs": []}).get("runs") or []


def lessons():
    return _load_json(LESSONS_FILE, {"runs": 0, "by_key": {}, "issues": {}, "updated": 0})


def learn(plan, critique_result):
    """Update real preference weights from this scored design outcome."""
    os.makedirs(DATA, exist_ok=True)
    h = _load_json(HISTORY_FILE, {"runs": []})
    runs = h.get("runs") or []
    runs.append({
        "t": int(time.time()),
        "prompt": str(plan.get("prompt") or "")[:180],
        "setting": plan.get("setting"), "mood": plan.get("mood"),
        "palette_rule": plan.get("palette_rule"), "camera": plan.get("camera"),
        "focal": plan.get("focal_x"), "time": plan.get("time"),
        "score": float(critique_result.get("score") or 0),
        "issues": list(critique_result.get("issues") or []),
        "signature": plan.get("signature"),
    })
    h["runs"] = runs[-200:]
    try:
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(h, f, ensure_ascii=False, indent=2)
    except Exception:
        return lessons()

    ls = lessons()
    by_key = ls.get("by_key") or {}
    for group, val in (("setting", plan.get("setting")), ("mood", plan.get("mood")),
                       ("palette", plan.get("palette_rule")), ("camera", plan.get("camera")),
                       ("time", plan.get("time"))):
        if not val:
            continue
        k = group + ":" + str(val)
        st = by_key.setdefault(k, {"n": 0, "sum": 0.0})
        st["n"] += 1
        st["sum"] += float(critique_result.get("score") or 0)
    issues = ls.get("issues") or {}
    for iss in (critique_result.get("issues") or []):
        issues[iss] = int(issues.get(iss) or 0) + 1
    ls.update({"runs": len(runs), "by_key": by_key, "issues": issues, "updated": int(time.time())})
    ls["best"] = {k: round(v["sum"] / max(1, v["n"]), 2)
                  for k, v in by_key.items() if v["n"] >= 2}
    ls["epsilon"] = max(0.12, 0.30 - len(runs) * 0.001)
    try:
        with open(LESSONS_FILE, "w", encoding="utf-8") as f:
            json.dump(ls, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return ls


def _weighted_choice(options, group, ls, rnd, forced=None):
    options = list(options or [])
    if forced is not None:
        return forced
    if not options:
        return None
    # explore sometimes so the system can still discover better options
    if not options or rnd.random() < float(ls.get("epsilon") or 0.22):
        return rnd.choice(options)
    best = ls.get("best") or {}
    weights = [max(0.25, float(best.get(group + ":" + str(o), 72.0)) - 45.0) ** 1.4 for o in options]
    total = sum(weights) or 1.0
    r = rnd.random() * total
    acc = 0.0
    for o, w in zip(options, weights):
        acc += w
        if r <= acc:
            return o
    return options[-1]


def _hsv(h, s, v):
    h = (h % 360) / 360.0
    r, g, b = colorsys.hsv_to_rgb(h, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return (int(r * 255), int(g * 255), int(b * 255))


def _mix(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3))


def _palette_from_harmony(base_h, rule, mood, rnd):
    """Colour-theory harmony: analogous / split-complementary / triadic."""
    if rule == "split-complementary":
        hs = [base_h, base_h + 150, base_h + 210]
    elif rule == "triadic":
        hs = [base_h, base_h + 120, base_h + 240]
    elif rule == "warm-golden":
        hs = [28, 42, 12]
    elif rule == "cool-nocturne":
        hs = [215, 235, 190]
    else:
        hs = [base_h - 26, base_h, base_h + 28]
    soft = mood in ("tender", "calm", "melancholy", "hopeful")
    sat = 0.42 if soft else 0.68
    val = 0.89 if soft else 0.86
    accents = [_hsv(h, max(0.28, sat + rnd.uniform(-0.08, 0.10)),
                    max(0.60, val + rnd.uniform(-0.08, 0.06))) for h in hs]
    dark_v = 0.22 if mood in ("mysterious", "bold") else 0.32
    return {
        "rule": rule,
        "base_hue": round(base_h, 1),
        "sky_top": _mix(accents[0], (30, 38, 62) if mood == "mysterious" else (52, 66, 88), 0.45),
        "sky_mid": _mix(accents[1], (255, 250, 240), 0.42),
        "sky_horizon": _mix(accents[2], (255, 248, 232), 0.62),
        "light": _hsv(hs[1] + 8, 0.55 if soft else 0.76, 0.98),
        "far": _mix(accents[0], (240, 244, 248), 0.52),
        "mid": _mix(accents[1], (120, 150, 130), 0.45),
        "near": _hsv(base_h + 30, max(0.20, sat * 0.65), dark_v + 0.22),
        "accent1": accents[1],
        "accent2": accents[2],
        "ink": _hsv(base_h + 180, 0.28, 0.24),
        "ground": _hsv(base_h + 28, max(0.18, sat * 0.55), dark_v + 0.12),
    }


BASE_HUE = {
    "tender": 28, "hopeful": 36, "calm": 175, "melancholy": 210,
    "mysterious": 232, "majestic": 22, "playful": 48, "bold": 315,
}
HARMONIES = ("analogous", "warm-golden", "split-complementary", "cool-nocturne", "triadic")
CAMERAS = ("wide", "medium", "closeup", "silhouette")
TIMES = ("sunrise", "day", "sunset", "night", "rain")


def analyze_brief(prompt, override=None, ls=None, rnd=None):
    """Turn a free-text brief into a concrete, justified design plan."""
    rnd = rnd or random.Random()
    ls = ls if ls is not None else lessons()
    t = str(prompt or "").strip()
    tl = t.lower()
    settings = _hits(tl, LEXICON["setting"])
    moods = _hits(tl, LEXICON["mood"])
    times = _hits(tl, LEXICON["time"])
    subjects = _hits(tl, LEXICON["subject"])
    styles = _hits(tl, LEXICON["style"])

    setting = _weighted_choice(settings or ["meadow", "home", "sea", "forest", "city", "mountain"],
                              "setting", ls, rnd, (override or {}).get("setting"))
    mood = _weighted_choice(moods or ["tender", "hopeful", "calm"],
                            "mood", ls, rnd, (override or {}).get("mood"))
    time_of_day = _weighted_choice(times or (["night"] if mood == "mysterious" else
                                             ["sunset", "sunrise", "day"]),
                                   "time", ls, rnd, (override or {}).get("time"))
    camera = _weighted_choice(CAMERAS, "camera", ls, rnd, (override or {}).get("camera"))
    rule = _weighted_choice(HARMONIES, "palette", ls, rnd, (override or {}).get("palette_rule"))
    style = styles[0] if styles else "storybook"

    # Lighting follows mood + time instead of being random decoration
    if time_of_day == "night" or mood == "mysterious":
        lighting = "moonlight + soft rim glow"
        base_h = 222
    elif time_of_day == "sunrise":
        lighting = "low warm backlight + long soft shadows"
        base_h = 30
    elif time_of_day == "sunset" or mood == "tender":
        lighting = "golden-hour diffuse key + rim light"
        base_h = 26
    elif time_of_day == "rain" or mood == "melancholy":
        lighting = "cool overcast sky + warm window/lantern pool"
        base_h = 205
    else:
        lighting = "soft directional daylight + atmospheric haze"
        base_h = BASE_HUE.get(mood, 28)
    if mood == "bold":
        base_h = 312
    pal = _palette_from_harmony(base_h, rule, mood, rnd)

    focal_x = _weighted_choice([0.33, 0.67], "focal", ls, rnd, (override or {}).get("focal_x"))
    if override and override.get("focal_x") is not None:
        focal_x = float(override["focal_x"])
    horizon = {"wide": 0.56, "medium": 0.60, "closeup": 0.68, "silhouette": 0.58}[camera]
    subject_scale = {"wide": 0.62, "medium": 1.0, "closeup": 1.55, "silhouette": 0.78}[camera]
    subject_pos = {"wide": 0.70, "medium": 0.64, "closeup": 0.62, "silhouette": 0.66}[camera]
    if focal_x > 0.5:
        subject_pos = 1.0 - subject_pos + 0.06

    props = []
    if setting == "sea":
        props = ["layered waves", "sun reflection shimmer", "distant sailboat"]
    elif setting == "city":
        props = ["varied skyline", "lit windows", "street lamps"]
    elif setting == "forest":
        props = ["atmospheric tree layers", "sunbeams through canopy", "fallen leaves"]
    elif setting == "mountain":
        props = ["hazy ridges", "valley mist", "foreground pines"]
    elif setting == "home":
        props = ["warm lit window", "cosy roof", "garden flowers"]
    elif setting == "temple":
        props = ["tiered roof", "golden spire", "lantern glow"]
    elif setting == "space":
        props = ["nebula wash", "star field", "ringed planet"]
    elif setting == "rain":
        props = ["rain streaks", "puddle reflections", "umbrella silhouette"]
    elif setting == "snow":
        props = ["snow drifts", "soft flakes", "warm cottage window"]
    elif setting == "desert":
        props = ["layered dunes", "warm haze", "caravan silhouette"]
    elif setting == "tech":
        props = ["geometric light grid", "glowing nodes", "soft bokeh"]
    else:
        props = ["rolling meadow", "wildflowers", "layered hills"]

    chosen_subjects = subjects or (["family"] if setting == "home" else
                                   ["child"] if style == "storybook" else ["family"])
    rationale = (
        f"เรื่อง '{t[:70]}' ถูกแปลเป็นฉาก {setting} ช่วง{time_of_day} อารมณ์ {mood} "
        f"จึงเลือกแสง {lighting} และสีแบบ {rule} (base hue {round(base_h)}) "
        f"จัดจุดเด่นที่ {int(focal_x * 100)}% ของกรอบตาม rule-of-thirds "
        f"มุมกล้อง {camera} เพื่อให้ {'เห็นมิติและบรรยากาศกว้าง' if camera == 'wide' else 'เนื้อเรื่องและตัวละครชัดเจนขึ้น'}"
    )
    sig = "|".join([setting, mood, time_of_day, rule, camera, str(focal_x)])
    return {
        "prompt": t, "setting": setting, "mood": mood, "time": time_of_day,
        "camera": camera, "palette_rule": rule, "style": style,
        "lighting": lighting, "palette": pal, "focal_x": focal_x,
        "horizon": horizon, "subject_scale": subject_scale,
        "subject_pos": subject_pos, "props": props,
        "subjects": chosen_subjects, "keywords": _hits(tl, LEXICON["setting"] + LEXICON["subject"]),
        "rationale": rationale, "signature": sig,
        "engine": "visual_designer v1 (in-house plan/critique/revise)",
    }


# ---------------------------------------------------------------------------
# 02 Layered painterly renderer
# ---------------------------------------------------------------------------
def _grad(w, h, stops):
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / max(1, h - 1)
        for i in range(len(stops) - 1):
            p0, c0 = stops[i]
            p1, c1 = stops[i + 1]
            if p0 <= t <= p1:
                u = (t - p0) / max(1e-6, p1 - p0)
                d.line((0, y, w, y), fill=_mix(c0, c1, u))
                break
    return im


def _soft_layer(base, painter, blur=0):
    ov = Image.new("RGBA", base.size, (0, 0, 0, 0))
    painter(ImageDraw.Draw(ov, "RGBA"))
    if blur > 0:
        ov = ov.filter(ImageFilter.GaussianBlur(blur))
    return Image.alpha_composite(base.convert("RGBA"), ov).convert("RGB")


def _clouds(im, plan, rnd):
    w, h = im.size
    pal = plan["palette"]
    night = plan["time"] == "night"
    col = _mix(pal["sky_horizon"], (40, 48, 74) if night else (255, 252, 246), 0.72)
    count = rnd.randrange(3, 6)

    def paint(d):
        for _ in range(count):
            cx = rnd.uniform(-0.1, 1.1) * w
            cy = rnd.uniform(0.06, plan["horizon"] * 0.62) * h
            cs = min(w, h) * rnd.uniform(0.035, 0.085)
            # shaded base + light top for volume
            for dx, dy, sc in [(-cs, cs * 0.15, 0.75), (0, cs * 0.1, 1.05), (cs, cs * 0.15, 0.8), (0, -cs * 0.25, 0.9)]:
                rr = cs * sc
                d.ellipse([cx + dx - rr, cy + dy - rr, cx + dx + rr, cy + dy + rr],
                          fill=(*col, 95 if night else 165))
            d.ellipse([cx - cs * 0.7, cy - cs * 0.55, cx + cs * 0.7, cy + cs * 0.2],
                      fill=(*pal["light"], 60 if night else 110))
    return _soft_layer(im, paint, blur=max(1.5, min(w, h) * 0.006))


def _light_source(im, plan, rnd):
    w, h = im.size
    pal = plan["palette"]
    night = plan["time"] == "night" or plan["mood"] == "mysterious"
    lx = (1.0 - plan["focal_x"]) * w + rnd.uniform(-0.06, 0.06) * w
    ly = h * (0.16 if night else 0.22 + (0.12 if plan["time"] in ("sunset", "sunrise") else 0.0))
    r = min(w, h) * (0.042 if night else 0.062)
    plan["light_pos"] = (round(lx / w, 3), round(ly / h, 3))

    def glow(d):
        for k in range(7, 0, -1):
            rr = r * (1 + k * 0.62)
            a = int((16 if night else 24) * (1 - k / 9))
            d.ellipse([lx - rr, ly - rr, lx + rr, ly + rr],
                      fill=(*pal["light"], max(3, a)))
        # gentle god rays for golden hour / backlight
        if plan["time"] in ("sunset", "sunrise", "day") and plan["mood"] in ("tender", "hopeful", "majestic"):
            for _ in range(6):
                ang = rnd.uniform(0.35, 2.75)
                ln = min(w, h) * rnd.uniform(0.4, 0.95)
                d.line([(lx, ly), (lx + math.cos(ang) * ln, ly + math.sin(ang) * ln)],
                       fill=(*pal["light"], 18), width=int(min(w, h) * rnd.uniform(0.015, 0.04)))
    im = _soft_layer(im, glow, blur=max(4, min(w, h) * 0.018))
    im = _soft_layer(im, lambda d: d.ellipse(
        [lx - r, ly - r, lx + r, ly + r],
        fill=(*pal["light"], 238 if night else 245)), blur=max(1.0, min(w, h) * 0.004))
    return im


def _stars(im, plan, rnd):
    w, h = im.size
    pal = plan["palette"]
    if plan["setting"] != "space" and plan["time"] not in ("night",):
        return im

    def paint(d):
        n = int(w * h / 2600) if plan["setting"] == "space" else int(w * h / 6500)
        for _ in range(n):
            x, y = rnd.uniform(0, w), rnd.uniform(0, h * plan["horizon"])
            rr = rnd.uniform(0.6, 2.2) * (min(w, h) / 720)
            a = rnd.randrange(80, 230)
            d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(*pal["light"], a))
        if plan["setting"] == "space":
            for _ in range(4):
                x, y = rnd.uniform(0, w), rnd.uniform(0, h * 0.55)
                rr = min(w, h) * rnd.uniform(0.18, 0.38)
                d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(*pal["accent2"], 16))
    return _soft_layer(im, paint, blur=max(2, min(w, h) * 0.008))


def _ridge(d, w, h, base, amp, phase, color, seed_freq=2.4):
    pts = [(0, h)]
    for x in range(0, w + 16, 16):
        u = x / max(1, w)
        y = base + amp * (0.55 * math.sin(u * math.pi * seed_freq + phase)
                          + 0.30 * math.sin(u * math.pi * seed_freq * 2.3 + phase * 1.7)
                          + 0.15 * math.cos(u * math.pi * seed_freq * 4.1 + phase))
        pts.append((x, y))
    pts.append((w, h))
    d.polygon(pts, fill=color)


def _background_layers(im, plan, rnd):
    w, h = im.size
    pal = plan["palette"]
    hor = h * plan["horizon"]
    setting = plan["setting"]
    haze = pal["sky_horizon"]

    if setting == "space":
        def paint(d):
            px, py = plan["focal_x"] * w, hor * 0.72
            pr = min(w, h) * 0.13
            d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(*pal["accent1"], 210))
            d.ellipse([px - pr * 0.78, py - pr * 0.95, px + pr * 0.78, py + pr * 0.95],
                      fill=(*pal["light"], 70))
            d.ellipse([px - pr * 2.1, py - pr * 0.28, px + pr * 2.1, py + pr * 0.28],
                      outline=(*pal["light"], 140), width=max(2, int(pr * 0.05)))
        return _soft_layer(im, paint, blur=2)

    # distant atmospheric ridges / skyline / sea line
    def far(d):
        c_far = _mix(haze, pal["far"], 0.55)
        if setting in ("city", "tech"):
            x = 0
            while x < w:
                bw = w * rnd.uniform(0.035, 0.075)
                bh = h * rnd.uniform(0.10, 0.32)
                d.rectangle([x, hor - bh, x + bw, hor + 4], fill=c_far)
                if rnd.random() < 0.4:
                    d.polygon([(x, hor - bh), (x + bw / 2, hor - bh - h * 0.05), (x + bw, hor - bh)], fill=c_far)
                x += bw + w * rnd.uniform(0.004, 0.018)
        elif setting == "sea":
            d.rectangle([0, hor - h * 0.012, w, hor + h * 0.02], fill=c_far)
        else:
            _ridge(d, w, h, hor - h * 0.03, h * 0.085, rnd.uniform(0, 6), c_far, 2.2)
    im = _soft_layer(im, far, blur=max(1, min(w, h) * 0.004))

    # middle layer (more saturated, sharper)
    def mid(d):
        c_mid = _mix(pal["mid"], haze, 0.22)
        if setting in ("mountain", "forest", "meadow", "desert"):
            _ridge(d, w, h, hor + h * 0.04, h * 0.075, rnd.uniform(0, 6), c_mid, 3.1)
        elif setting == "city":
            x = 0
            while x < w:
                bw = w * rnd.uniform(0.04, 0.09)
                bh = h * rnd.uniform(0.06, 0.20)
                top = hor - bh
                d.rectangle([x, top, x + bw, h], fill=c_mid)
                # lit windows (warm memory of home in a city)
                wc = (*pal["light"], 175 if plan["time"] != "day" else 70)
                for wy in range(int(top + h * 0.02), int(hor), max(8, int(h * 0.024))):
                    for wx in range(int(x + bw * 0.12), int(x + bw * 0.85), max(8, int(bw * 0.24))):
                        if rnd.random() < (0.45 if plan["time"] == "night" else 0.22):
                            d.rectangle([wx, wy, wx + max(3, int(bw * 0.10)), wy + max(3, int(h * 0.011))], fill=wc)
                x += bw + w * rnd.uniform(0.002, 0.012)
        elif setting == "sea":
            # water body with graded tint + shimmering reflection path
            water = _mix(pal["mid"], pal["ink"], 0.35)
            d.rectangle([0, hor, w, h], fill=(*water, 235))
            lx = plan["light_pos"][0] * w
            for k in range(46):
                yy = hor + (h - hor) * (k / 46.0) ** 1.25
                spread = (0.03 + 0.16 * (k / 46.0)) * w
                seg = max(6, spread * rnd.uniform(0.35, 0.85))
                cx = lx + rnd.uniform(-spread * 0.35, spread * 0.35)
                d.line([(cx - seg / 2, yy), (cx + seg / 2, yy)],
                       fill=(*pal["light"], int(150 * (1 - k / 54))), width=max(1, int(h * 0.003)))
            for k in range(16):
                yy = hor + (h - hor) * rnd.random() ** 1.3
                cx = rnd.random() * w
                seg = w * rnd.uniform(0.03, 0.12)
                d.line([(cx, yy), (cx + seg, yy)], fill=(*haze, 60), width=max(1, int(h * 0.002)))
        else:
            _ridge(d, w, h, hor + h * 0.10, h * 0.06, rnd.uniform(0, 6), c_mid, 2.7)
    return _soft_layer(im, mid, blur=max(0.6, min(w, h) * 0.002))


def _tree(d, x, y, s, pal, rnd, tint=0.0):
    trunk = _mix((96, 70, 56), pal["ink"], tint)
    d.line([(x, y), (x, y - s * 1.15)], fill=trunk, width=max(2, int(s * 0.13)))
    for dx in (-0.35, 0.35):
        d.line([(x, y - s * 0.65), (x + dx * s, y - s * 1.05)], fill=trunk, width=max(1, int(s * 0.06)))
    canopy = _mix((112, 170, 112), pal["mid"], tint)
    light = _mix(canopy, pal["light"], 0.32)
    for cx, cy, r in [(-0.45, -1.15, 0.55), (0.0, -1.48, 0.68), (0.48, -1.18, 0.55), (0.0, -1.12, 0.62)]:
        rr = s * r
        d.ellipse([x + cx * s - rr, y + cy * s - rr, x + cx * s + rr, y + cy * s + rr], fill=canopy)
    d.ellipse([x - s * 0.42, y - s * 1.85, x + s * 0.30, y - s * 1.20], fill=light)


def _house(d, x, y, s, pal, night=False):
    wall = _mix((255, 240, 216), pal["light"], 0.12)
    roof = _mix((204, 112, 88), pal["accent1"], 0.28)
    d.rectangle([x - s * 0.75, y - s * 0.95, x + s * 0.75, y], fill=wall, outline=pal["ink"], width=max(1, int(s * 0.02)))
    d.polygon([(x - s * 0.95, y - s * 0.92), (x, y - s * 1.65), (x + s * 0.95, y - s * 0.92)],
              fill=roof, outline=pal["ink"])
    # warm window glowing in the evening
    wc = (255, 224, 138) if night else (255, 240, 200)
    d.rounded_rectangle([x - s * 0.5, y - s * 0.72, x - s * 0.12, y - s * 0.34], radius=max(2, int(s * 0.04)), fill=wc, outline=pal["ink"], width=2)
    d.line([(x - s * 0.31, y - s * 0.72), (x - s * 0.31, y - s * 0.34)], fill=pal["ink"], width=1)
    d.rounded_rectangle([x + s * 0.14, y - s * 0.62, x + s * 0.52, y], radius=max(2, int(s * 0.04)), fill=_mix((150, 104, 78), pal["ink"], 0.2), outline=pal["ink"], width=2)
    d.ellipse([x + s * 0.42, y - s * 0.34, x + s * 0.48, y - s * 0.28], fill=wc)


def _temple(d, x, y, s, pal):
    gold = _mix((244, 198, 108), pal["light"], 0.3)
    roof = _mix((178, 74, 62), pal["accent1"], 0.2)
    d.rectangle([x - s * 0.7, y - s * 0.7, x + s * 0.7, y], fill=(246, 232, 210), outline=pal["ink"], width=2)
    for k in range(3):
        ww = s * (1.05 - k * 0.22)
        yy = y - s * (0.66 + k * 0.28)
        d.polygon([(x - ww, yy), (x, yy - s * 0.24), (x + ww, yy)], fill=roof, outline=pal["ink"])
        d.line([(x - ww, yy), (x + ww, yy)], fill=gold, width=max(2, int(s * 0.025)))
    d.line([(x, y - s * 1.42), (x, y - s * 1.85)], fill=gold, width=max(2, int(s * 0.035)))


def _foreground(im, plan, rnd):
    w, h = im.size
    pal = plan["palette"]
    hor = h * plan["horizon"]
    setting = plan["setting"]
    night = plan["time"] == "night"

    def paint(d):
        ground = _mix(pal["ground"], pal["ink"], 0.18)
        if setting == "sea":
            for _ in range(5):
                y = h * rnd.uniform(0.70, 0.96)
                pts = [(0, h)]
                for x in range(0, w + 24, 24):
                    pts.append((x, y + math.sin(x / (w * 0.09) + rnd.random() * 0.1) * h * 0.008))
                pts.append((w, h))
                d.polygon(pts, fill=(*ground, 70))
        elif setting == "city":
            d.rectangle([0, h * 0.88, w, h], fill=(*pal["ink"], 215))
            for x in range(0, w, max(30, int(w * 0.06))):
                d.rectangle([x, h * 0.84, x + w * 0.012, h * 0.88], fill=(*pal["light"], 120))
        elif setting == "space":
            d.ellipse([-w * 0.15, h * 0.86, w * 0.55, h * 1.32], fill=(*pal["ink"], 220))
        else:
            _ridge(d, w, h, h * 0.90, h * 0.035, rnd.uniform(0, 6), (*ground, 240), 1.7)

        # setting-specific scene props
        if setting in ("meadow", "home", "forest", "mountain"):
            for _ in range(rnd.randrange(5, 9)):
                x = rnd.uniform(0.03, 0.97) * w
                y = h * rnd.uniform(0.72, 0.94)
                s = min(w, h) * rnd.uniform(0.055, 0.11)
                _tree(d, x, y, s, pal, rnd, tint=0.25 if x > w * 0.55 else 0.05)
        if setting == "home":
            _house(d, w * (0.24 if plan["focal_x"] > 0.5 else 0.76), h * 0.84,
                   min(w, h) * 0.15, pal, night=night)
        if setting == "temple":
            _temple(d, w * (0.30 if plan["focal_x"] > 0.5 else 0.70), h * 0.86,
                    min(w, h) * 0.16, pal)
        if setting in ("meadow", "home", "forest"):
            for _ in range(38):
                x = rnd.uniform(0, w)
                y = h * rnd.uniform(0.80, 0.99)
                rr = min(w, h) * rnd.uniform(0.002, 0.006)
                d.ellipse([x - rr, y - rr, x + rr, y + rr],
                          fill=(*rnd.choice([pal["accent1"], pal["accent2"], pal["light"]]), 190))
                d.line([(x, y), (x, y + rr * 5)], fill=(*pal["ground"], 150), width=1)
        if setting == "rain":
            for _ in range(90):
                x, y = rnd.uniform(0, w), rnd.uniform(0, h)
                ln = h * rnd.uniform(0.02, 0.06)
                d.line([(x, y), (x - ln * 0.16, y + ln)], fill=(*pal["light"], rnd.randrange(45, 115)), width=1)
        if setting == "snow":
            for _ in range(80):
                x, y = rnd.uniform(0, w), rnd.uniform(0, h)
                rr = min(w, h) * rnd.uniform(0.002, 0.006)
                d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(255, 255, 255, rnd.randrange(110, 220)))
        if night or plan["mood"] in ("tender", "calm"):
            for _ in range(18):
                x, y = rnd.uniform(0, w), h * rnd.uniform(0.35, 0.88)
                rr = min(w, h) * rnd.uniform(0.002, 0.005)
                d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(*pal["light"], rnd.randrange(90, 200)))
    return _soft_layer(im, paint, blur=max(0.5, min(w, h) * 0.0015))


def _character(d, x, y, s, pal, rnd, pose="stand", coat=None, skin=None, hair=None):
    """Expressive storybook figure with contact shadow, clothes, face and rim light."""
    coat = coat or pal["accent1"]
    skin = skin or (252, 216, 184)
    hair = hair or _mix((88, 62, 52), pal["ink"], 0.3)
    ink = pal["ink"]
    # ground shadow
    d.ellipse([x - s * 0.55, y + s * 0.02, x + s * 0.55, y + s * 0.16], fill=(*ink, 65))
    # legs
    step = s * (0.16 if pose in ("walk", "hand_in_hand") else 0.0)
    d.line([(x - s * 0.16, y - s * 0.48), (x - s * 0.18 - step, y)], fill=ink, width=max(3, int(s * 0.10)))
    d.line([(x + s * 0.16, y - s * 0.48), (x + s * 0.18 + step, y)], fill=ink, width=max(3, int(s * 0.10)))
    # coat / body
    body = [x - s * 0.34, y - s * 1.42, x + s * 0.34, y - s * 0.40]
    d.rounded_rectangle(body, radius=int(s * 0.20), fill=coat, outline=ink, width=max(2, int(s * 0.025)))
    # rim light on the light-facing side
    rimx = x + s * 0.28
    d.line([(rimx, y - s * 1.25), (rimx + s * 0.03, y - s * 0.50)],
           fill=(*pal["light"], 145), width=max(2, int(s * 0.045)))
    # arms
    if pose == "wave":
        d.line([(x + s * 0.28, y - s * 1.20), (x + s * 0.58, y - s * 1.65)], fill=coat, width=max(3, int(s * 0.12)))
        d.ellipse([x + s * 0.50, y - s * 1.78, x + s * 0.66, y - s * 1.60], fill=skin)
        d.line([(x - s * 0.28, y - s * 1.20), (x - s * 0.40, y - s * 0.68)], fill=coat, width=max(3, int(s * 0.12)))
    elif pose in ("hug", "hand_in_hand"):
        d.line([(x + s * 0.28, y - s * 1.20), (x + s * 0.56, y - s * 0.90)], fill=coat, width=max(3, int(s * 0.12)))
        d.ellipse([x + s * 0.50, y - s * 0.98, x + s * 0.63, y - s * 0.84], fill=skin)
        d.line([(x - s * 0.28, y - s * 1.20), (x - s * 0.44, y - s * 0.72)], fill=coat, width=max(3, int(s * 0.12)))
    else:
        d.line([(x - s * 0.28, y - s * 1.20), (x - s * 0.40, y - s * 0.68)], fill=coat, width=max(3, int(s * 0.12)))
        d.line([(x + s * 0.28, y - s * 1.20), (x + s * 0.40, y - s * 0.68)], fill=coat, width=max(3, int(s * 0.12)))
    # head + hair + face
    hr = s * 0.30
    hy = y - s * 1.74
    d.ellipse([x - hr, hy - hr, x + hr, hy + hr], fill=skin, outline=ink, width=max(1, int(s * 0.02)))
    d.pieslice([x - hr - 2, hy - hr - 3, x + hr + 2, hy + hr * 0.85], 180, 360, fill=hair)
    d.polygon([(x - hr * 0.9, hy - hr * 0.2), (x - hr * 1.05, hy + hr * 0.85), (x - hr * 0.45, hy + hr * 0.25)], fill=hair)
    ex = hr * 0.36
    d.ellipse([x - ex - hr * 0.08, hy - hr * 0.08, x - ex + hr * 0.08, hy + hr * 0.10], fill=ink)
    d.ellipse([x + ex - hr * 0.08, hy - hr * 0.08, x + ex + hr * 0.08, hy + hr * 0.10], fill=ink)
    d.arc([x - hr * 0.35, hy + hr * 0.08, x + hr * 0.35, hy + hr * 0.55], 15, 165, fill=ink, width=max(1, int(s * 0.025)))
    d.ellipse([x - hr * 0.68, hy + hr * 0.22, x - hr * 0.38, hy + hr * 0.40], fill=(244, 155, 150, 110))
    d.ellipse([x + hr * 0.38, hy + hr * 0.22, x + hr * 0.68, hy + hr * 0.40], fill=(244, 155, 150, 110))


def _subjects(im, plan, rnd):
    w, h = im.size
    pal = plan["palette"]
    subs = plan["subjects"]
    n = 2 if any(k in subs for k in ("family", "couple", "friends")) else (1 if "child" in subs else 0)
    if plan["camera"] == "silhouette" or plan["setting"] == "space" or plan["setting"] == "tech":
        n = min(n, 1) if plan["style"] != "storybook" else n
    if n == 0:
        return im
    s = min(w, h) * 0.135 * plan["subject_scale"]
    cx = plan["subject_pos"] * w
    cy = h * 0.91
    coat_a = _mix(pal["accent1"], (120, 160, 196), 0.25)
    coat_b = _mix(pal["accent2"], (230, 140, 120), 0.25)
    pose = "hand_in_hand" if n == 2 else ("wave" if rnd.random() < 0.45 else "stand")

    def paint(d):
        if n == 2:
            _character(d, cx - s * 0.62, cy, s, pal, rnd, pose, coat=coat_a)
            _character(d, cx + s * 0.62 + s * 0.08, cy + s * 0.10, s * 0.76, pal, rnd, pose, coat=coat_b)
            # joined hands
            d.line([(cx - s * 0.20, cy - s * 0.86), (cx + s * 0.30, cy - s * 0.72)],
                   fill=(252, 216, 184), width=max(3, int(s * 0.085)))
        else:
            _character(d, cx, cy, s * 1.05, pal, rnd, pose, coat=coat_a)
        if "cat" in subs or (plan["setting"] == "home" and rnd.random() < 0.7):
            px, py = cx - s * 1.55, cy + s * 0.02
            pr = s * 0.24
            d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(250, 220, 172), outline=pal["ink"], width=2)
            d.polygon([(px - pr, py - pr * 0.4), (px - pr, py - pr * 1.7), (px - pr * 0.25, py - pr)], fill=(250, 220, 172))
            d.polygon([(px + pr, py - pr * 0.4), (px + pr, py - pr * 1.7), (px + pr * 0.25, py - pr)], fill=(250, 220, 172))
            d.ellipse([px - pr * 0.4, py - pr * 0.15, px - pr * 0.25, py], fill=pal["ink"])
            d.ellipse([px + pr * 0.25, py - pr * 0.15, px + pr * 0.4, py], fill=pal["ink"])
        if "lantern" in subs:
            lx = cx + s * (1.15 if n == 1 else 1.6)
            ly = cy - s * 1.05
            lr = s * 0.18
            d.line([(lx, ly - lr * 2), (lx, ly - lr)], fill=pal["ink"], width=2)
            d.rounded_rectangle([lx - lr, ly - lr, lx + lr, ly + lr], radius=3, fill=(255, 222, 130), outline=pal["ink"], width=2)
    im = _soft_layer(im, paint, blur=0)
    # warm halo around the drawing for storybook cohesion
    if plan["mood"] in ("tender", "hopeful", "calm"):
        def halo(d):
            lx, ly = plan["light_pos"][0] * w, plan["light_pos"][1] * h
            d.ellipse([lx - w * 0.35, ly - h * 0.30, lx + w * 0.35, ly + h * 0.30], fill=(*pal["light"], 14))
        im = _soft_layer(im, halo, blur=max(4, min(w, h) * 0.03))
    return im


def _finish(im, plan, rnd, caption=None, total=1):
    w, h = im.size
    pal = plan["palette"]
    # gentle contrast + colour grade
    im = ImageEnhance.Contrast(im).enhance(1.05 if plan["mood"] != "bold" else 1.12)
    im = ImageEnhance.Color(im).enhance(0.96 if plan["mood"] in ("tender", "calm") else 1.06)
    # vignette
    ov = Image.new("L", (w, h), 0)
    ImageDraw.Draw(ov).ellipse((-w * 0.16, -h * 0.16, w * 1.16, h * 1.16), fill=215)
    ov = ov.filter(ImageFilter.GaussianBlur(max(4, min(w, h) * 0.10)))
    im = Image.composite(im, Image.new("RGB", (w, h), _mix(pal["ink"], (12, 14, 22), 0.5)), ov)
    # soft deterministic film grain (small random tile upscaled to avoid slow per-pixel work)
    gw, gh = max(32, w // 6), max(32, h // 6)
    grain = Image.new("L", (gw, gh))
    grain.putdata([rnd.randrange(116, 140) for _ in range(gw * gh)])
    grain = grain.resize((w, h), Image.BILINEAR)
    grain_rgb = Image.merge("RGB", (grain, grain, grain))
    im = ImageChops.soft_light(im, grain_rgb)
    if caption:
        im = _caption(im, caption, plan, total)
    return im


def _caption(im, caption, plan, total=1):
    w, h = im.size
    pal = plan["palette"]
    band = int(h * 0.26)
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    d.rectangle([0, h - band, w, h], fill=(*pal["ink"], 175))
    d.rounded_rectangle([int(w * 0.02), int(h * 0.02), int(w * 0.98), int(h * 0.98)],
                        radius=int(min(w, h) * 0.02), outline=(255, 248, 234, 130), width=2)
    im = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")
    d = ImageDraw.Draw(im)
    pad = int(w * 0.055)
    fh = _font(int(min(w, h) * 0.045), bold=True)
    fb = _font(int(min(w, h) * 0.030))
    fs = _font(int(min(w, h) * 0.021))
    d.text((pad, int(h * 0.038)), "ZYPHERE  •  VISUAL DESIGNER", font=fs, fill=(*pal["light"], 230))
    y = h - band + int(h * 0.025)
    for ln in _wrap(d, str(caption.get("title") or ""), fh, w - pad * 2)[:1]:
        d.text((pad + 2, y + 2), ln, font=fh, fill=(20, 16, 14))
        d.text((pad, y), ln, font=fh, fill=(255, 244, 222))
        y += int(h * 0.062)
    for ln in _wrap(d, str(caption.get("text") or ""), fb, w - pad * 2)[:2]:
        d.text((pad, y), ln, font=fb, fill=(248, 238, 224))
        y += int(h * 0.046)
    return im


def render_plan(plan, size=(960, 540), caption=None, total=1, seed=None):
    rnd = random.Random(seed if seed is not None else int(hashlib.md5(
        (plan.get("signature", "") + str(plan.get("prompt", "")) + str(plan.get("_salt", ""))).encode("utf-8", "ignore")
    ).hexdigest()[:8], 16))
    w, h = int(size[0]), int(size[1])
    pal = plan["palette"]
    stops = [(0.0, pal["sky_top"]), (0.45, pal["sky_mid"]), (1.0, pal["sky_horizon"])]
    im = _grad(w, h, stops)
    im = _stars(im, plan, rnd)
    im = _light_source(im, plan, rnd)
    im = _clouds(im, plan, rnd)
    im = _background_layers(im, plan, rnd)
    im = _foreground(im, plan, rnd)
    im = _subjects(im, plan, rnd)
    im = _finish(im, plan, rnd, caption=caption, total=total)
    return im


# ---------------------------------------------------------------------------
# 03 Measurable self-critique
# ---------------------------------------------------------------------------
def _histogram(im, bins=16):
    small = im.convert("RGB").resize((96, 64), Image.BILINEAR)
    h = [0.0] * (bins * 3)
    for r, g, b in small.getdata():
        h[r * bins // 256] += 1
        h[bins + g * bins // 256] += 1
        h[2 * bins + b * bins // 256] += 1
    n = 96 * 64
    return [v / n for v in h]


def critique_image(im, plan=None, recent=None):
    """Honest pixel-level critique: no hallucinated quality, only measured signals."""
    small = im.convert("RGB").resize((160, 100), Image.BILINEAR)
    stat = ImageStat.Stat(small.convert("L"))
    lum = list(small.convert("L").getdata())
    lum.sort()
    p5, p95 = lum[int(len(lum) * 0.05)], lum[int(len(lum) * 0.95)]
    contrast = round(float(stat.stddev[0]), 2)
    dyn = int(p95 - p5)
    # visual mass balance (dark/light centroid across halves)
    left = sum(small.crop((0, 0, 80, 100)).convert("L").getdata()) / 8000.0
    right = sum(small.crop((80, 0, 160, 100)).convert("L").getdata()) / 8000.0
    balance = round(1.0 - min(1.0, abs(left - right) / 120.0), 3)
    # edge/detail density via Laplacian variance proxy
    lap = ImageFilter.Kernel((3, 3), (0, 1, 0, 1, -4, 1, 0, 1, 0), scale=1, offset=128)
    detail = round(float(ImageStat.Stat(small.convert("L").filter(lap).crop((3, 3, 157, 97))).var[0]), 2)
    # colour richness: distinct hue buckets among saturated pixels
    buckets = set()
    for r, g, b in list(small.getdata())[::7]:
        mx, mn = max(r, g, b), min(r, g, b)
        if mx - mn > 38:
            hh, ss, _ = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
            buckets.add(int(hh * 12))
    colour_richness = len(buckets)
    # focal alignment: brightest horizontal band in the upper 55% (light source)
    # versus the nearest rule-of-thirds line; avoids horizon-band bias.
    lum_small = small.convert("L")
    prof = [0.0] * 160
    for y in range(0, int(100 * 0.55)):
        for x in range(160):
            prof[x] += lum_small.getpixel((x, y))
    smooth = [sum(prof[max(0, i - 4):min(160, i + 5)]) / 9.0 for i in range(160)]
    bx = smooth.index(max(smooth)) / 159.0
    third_dist = min(abs(bx - 0.33), abs(bx - 0.67))
    focal = round(1.0 - min(1.0, third_dist / 0.22), 3)

    # novelty against recent runs (histogram L1 distance)
    hist = _histogram(small)
    novelty = 1.0
    if recent:
        dists = [sum(abs(a - b) for a, b in zip(hist, r)) / 2.0 for r in recent]
        novelty = round(max(0.0, min(1.0, (min(dists) if dists else 1.0) / 0.45)), 3)

    issues = []
    suggestions = []
    if contrast < 30:
        issues.append("low-contrast"); suggestions.append("เพิ่มแสง rim และปรับ S-curve ให้มิติชัดขึ้น")
    if dyn < 95:
        issues.append("flat-dynamic-range"); suggestions.append("ขยายช่วงแสง-เงาระหว่างท้องฟ้ากับฉากหน้า")
    if balance < 0.72:
        issues.append("unbalanced"); suggestions.append("เลื่อนจุดเด่นหรือเพิ่มองค์ประกอบถ่วงน้ำหนักอีกฝั่ง")
    if detail < 12:
        issues.append("low-detail"); suggestions.append("เพิ่มชั้นต้นไม้/แสง/พื้นผิวและความคมระดับปานกลาง")
    if colour_richness < 3:
        issues.append("monochrome"); suggestions.append("เพิ่มสีเสริมจาก harmony ที่เลือกให้มีชีวิตชีวา")
    if focal < 0.55:
        issues.append("off-thirds"); suggestions.append("จัดแสงหลักหรือตัวละครให้ตรง rule-of-thirds")
    if novelty < 0.35:
        issues.append("repetitive"); suggestions.append("เปลี่ยนชุดสี/มุมกล้อง/ฉากเพื่อไม่ให้ซ้ำผลงานก่อนหน้า")

    score = (
        22 * min(1.0, contrast / 58.0)
        + 16 * min(1.0, dyn / 175.0)
        + 16 * balance
        + 14 * min(1.0, detail / 55.0)
        + 12 * min(1.0, colour_richness / 6.0)
        + 10 * focal
        + 10 * novelty
    )
    score = max(0, min(100, round(score - 5 * len(issues), 1)))
    return {
        "score": score, "ok": score >= 68 and not any(i in ("low-contrast", "repetitive") for i in issues),
        "issues": issues, "suggestions": suggestions,
        "metrics": {"contrast": contrast, "dynamic_range": dyn, "balance": balance,
                    "detail": detail, "colour_richness": colour_richness,
                    "focal_alignment": focal, "novelty": novelty},
    }


def _repair(im, q, plan):
    """Apply targeted, measurable fixes based on the critique."""
    issues = set(q.get("issues") or [])
    out = im
    if "low-contrast" in issues or "flat-dynamic-range" in issues:
        out = ImageEnhance.Contrast(out).enhance(1.16)
        out = ImageEnhance.Brightness(out).enhance(1.04)
    if "low-detail" in issues:
        out = out.filter(ImageFilter.UnsharpMask(radius=1.4, percent=115, threshold=3))
    if "monochrome" in issues:
        out = ImageEnhance.Color(out).enhance(1.25)
    if "off-thirds" in issues and plan:
        w, h = out.size
        lx, ly = plan.get("light_pos", (0.33, 0.22))
        pal = plan.get("palette") or {}
        light = pal.get("light", (255, 235, 190))
        ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        rr = min(w, h) * 0.16
        cx, cy = lx * w, ly * h
        ImageDraw.Draw(ov, "RGBA").ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(*light, 48))
        out = Image.alpha_composite(out.convert("RGBA"), ov.filter(ImageFilter.GaussianBlur(min(w, h) * 0.04))).convert("RGB")
    return out


def _recent_histograms(n=12):
    out = []
    try:
        hp = os.path.join(DATA, "visual_design_previews.json")
        if os.path.exists(hp):
            d = json.load(open(hp, encoding="utf-8"))
            out = [list(x) for x in (d.get("histograms") or [])][-n:]
    except Exception:
        pass
    return out


def _save_recent_histogram(hist):
    os.makedirs(DATA, exist_ok=True)
    hp = os.path.join(DATA, "visual_design_previews.json")
    try:
        d = _load_json(hp, {"histograms": []})
        hs = d.get("histograms") or []
        hs.append(hist)
        d["histograms"] = hs[-12:]
        with open(hp, "w", encoding="utf-8") as f:
            json.dump(d, f)
    except Exception:
        pass


def design(prompt, size=(960, 540), candidates=3, caption=None, total=1,
           override=None, seed=None, auto_learn=True):
    """Autonomous design loop: plan -> variants -> critique -> repair -> learn."""
    ls = lessons()
    recent = _recent_histograms()
    base_seed = seed if seed is not None else int(hashlib.md5(
        (str(prompt or "") + "|" + str(time.time_ns()) + "|" + str(random.randint(0, 999999))).encode("utf-8", "ignore")
    ).hexdigest()[:8], 16)
    attempts = []
    best = None
    for k in range(max(1, int(candidates))):
        rnd = random.Random(base_seed + k * 7919)
        plan = analyze_brief(prompt, override=override, ls=ls, rnd=rnd)
        plan["_salt"] = str(k) + ":" + str(base_seed)
        im = render_plan(plan, size=size, caption=caption, total=total, seed=base_seed + k * 7919)
        q = critique_image(im, plan, recent)
        rec = {"candidate": k + 1, "plan": {kk: plan.get(kk) for kk in
               ("setting", "mood", "time", "camera", "palette_rule", "lighting", "focal_x", "rationale")},
               "before": q}
        # targeted repair when critique finds a concrete weakness
        if not q["ok"] or q["score"] < 80:
            fixed = _repair(im, q, plan)
            q2 = critique_image(fixed, plan, recent)
            if q2["score"] >= q["score"]:
                im, q = fixed, q2
                rec["repaired"] = True
                rec["after"] = q
        rec["score"] = q["score"]
        attempts.append(rec)
        if best is None or q["score"] > best[0]:
            best = (q["score"], im, plan, q, k)
    score, im, plan, q, k = best
    hist = _histogram(im)
    if auto_learn:
        learn(plan, q)
        _save_recent_histogram(hist)
    return {
        "ok": q["ok"], "image": im, "quality": q, "plan": plan,
        "candidates": len(attempts), "selected": k + 1, "attempts": attempts,
        "learned_runs": (ls.get("runs") or 0) + 1,
    }
