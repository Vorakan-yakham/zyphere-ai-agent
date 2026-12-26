# -*- coding: utf-8 -*-
"""Zyphere Nano Banana adapter — Google Gemini native image generation & editing.

Honest scope:
- Only active when GEMINI_API_KEY is supplied in the environment (never stored in code).
- Uses the official Gemini REST endpoint:
  POST https://generativelanguage.googleapis.com/v1beta/interactions
  with header "Api-Revision: 2026-05-20".
- Calls a third-party generative image model (Google Gemini Nano Banana family).
  It is NOT an in-house algorithm, NOT Adobe Photoshop, and NOT a copied model weight.
- Images returned by the provider carry Google's SynthID watermark.
- Supports text-to-image, text+image editing, multi-turn editing via
  previous_interaction_id, transparency, layer decomposition and Search grounding.
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import time
import uuid
from PIL import Image

import requests

ROOT = os.path.dirname(os.path.abspath(__file__))
MEDIA = os.path.join(ROOT, "media")
DATA = os.path.join(ROOT, "data")
SESSIONS = os.path.join(DATA, "nano_banana_sessions.json")

API_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
API_REVISION = "2026-05-20"
DEFAULT_MODEL = "gemini-nano-banana-3"
MAX_INPUT_BYTES = 18 * 1024 * 1024

FEATURES = [
    "text-to-image (โฟโตเรียล / กราฟฟิก / โปสเตอร์ / ตัวอักษร)",
    "image editing (แก้ไข/ตกแต่ง/เปลี่ยนพื้นหลัง/ลบวัตถุ ด้วยข้อความ)",
    "multi-turn edit ต่อเนื่องด้วย previous_interaction_id",
    "alpha transparency / layer decomposition / upscale / Search grounding",
]


def api_key() -> str:
    return str(os.environ.get("GEMINI_API_KEY") or "").strip()


def model_name() -> str:
    return str(os.environ.get("GEMINI_IMAGE_MODEL") or DEFAULT_MODEL).strip() or DEFAULT_MODEL


def available() -> bool:
    return bool(api_key())


def status() -> dict:
    return {
        "ok": True,
        "engine": "gemini_nano_banana",
        "provider": "Google Gemini API",
        "configured": available(),
        "model": model_name(),
        "endpoint": "v1beta/interactions",
        "api_revision": API_REVISION,
        "features": FEATURES,
        "synthid_watermark": True,
        "in_house": False,
        "generative_image_model": True,
        "note": (
            "พร้อมใช้งานเมื่อตั้ง GEMINI_API_KEY (ใส่ใน Environment เท่านั้น) — "
            "สร้าง/ตัดต่อภาพด้วยโมเดลภายนอกของ Google ไม่ใช่อัลกอริทึมในบ้าน"
            if available() else
            "ยังไม่ได้ตั้ง GEMINI_API_KEY — ตั้งค่าใน Environment เพื่อเปิดใช้การสร้างและตัดต่อภาพระดับกราฟฟิก"
        ),
    }


def _clean_error(text: str) -> str:
    s = str(text or "")[:240]
    key = api_key()
    if key:
        s = s.replace(key, "[REDACTED]")
    return re.sub(r"\s+", " ", s).strip()


def _extract_images(resp: dict) -> list[bytes]:
    """Collect image bytes from output_image or interleaved steps."""
    out = []

    # Convenience property returned by the REST API (output_image.data)
    for holder in (resp, resp.get("interaction") if isinstance(resp.get("interaction"), dict) else None):
        oi = holder.get("output_image") if isinstance(holder, dict) else None
        if isinstance(oi, dict) and isinstance(oi.get("data"), str) and len(oi["data"]) > 64:
            try:
                raw = base64.b64decode(oi["data"])
                if len(raw) > 256:
                    out.append(raw)
            except Exception:
                pass

    def take(obj):
        if not isinstance(obj, dict):
            return
        if obj.get("type") == "image" or "mime_type" in obj:
            data = obj.get("data")
            if isinstance(data, str) and len(data) > 64:
                try:
                    raw = base64.b64decode(data)
                    if len(raw) > 256:
                        out.append(raw)
                except Exception:
                    pass
        for v in obj.values():
            if isinstance(v, dict):
                take(v)
            elif isinstance(v, list):
                for it in v:
                    if isinstance(it, dict):
                        take(it)

    take(resp)
    # keep unique by size+prefix, preserve order
    seen = set()
    uniq = []
    for b in out:
        sig = (len(b), b[:32])
        if sig not in seen:
            seen.add(sig)
            uniq.append(b)
    return uniq


def _extract_interaction_id(resp: dict) -> str:
    for k in ("id", "interaction_id", "response_id", "name"):
        if resp.get(k):
            return str(resp[k])[:160]
    nested = resp.get("interaction") if isinstance(resp.get("interaction"), dict) else {}
    return str(nested.get("id") or "")[:160]


def _load_image(src) -> tuple[bytes, str]:
    """Accept /media/name, local path under ROOT, http(s) URL, data URL or raw base64."""
    s = str(src or "").strip()
    if not s:
        raise ValueError("ไม่พบไฟล์ภาพต้นฉบับ")
    if s.startswith("data:") and "," in s:
        head, _, payload = s.partition(",")
        mime = head[5:].split(";")[0] or "image/png"
        raw = base64.b64decode(payload)
    elif re.match(r"^https?://", s, re.I):
        r = requests.get(s, headers={"User-Agent": "ZyphereAI/1.0"}, timeout=25)
        r.raise_for_status()
        raw = r.content
        mime = (r.headers.get("Content-Type") or "image/png").split(";")[0].strip()
    elif re.match(r"^[A-Za-z0-9+/=\r\n]{80,}$", s):
        raw = base64.b64decode(s)
        mime = "image/png"
    else:
        p = s
        if p.startswith("/media/"):
            p = os.path.join(MEDIA, os.path.basename(p))
        p = os.path.abspath(p)
        if not (p.startswith(os.path.abspath(MEDIA) + os.sep)
                or p.startswith(os.path.abspath(ROOT) + os.sep)):
            raise ValueError("อนุญาตเฉพาะไฟล์ภาพในโปรเจกต์")
        with open(p, "rb") as f:
            raw = f.read()
        ext = os.path.splitext(p)[1].lower()
        mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
                ".gif": "image/gif"}.get(ext, "image/png")
    if len(raw) > MAX_INPUT_BYTES:
        raise ValueError("ภาพต้นฉบับใหญ่เกิน 18 MB")
    with Image.open(io.BytesIO(raw)) as im:
        im.verify()
    if mime not in ("image/png", "image/jpeg", "image/webp", "image/gif"):
        mime = "image/png"
    return raw, mime


def _save_image(raw: bytes, prefix: str = "nb", idx: int = 0) -> str:
    os.makedirs(MEDIA, exist_ok=True)
    with Image.open(io.BytesIO(raw)) as im:
        im.load()
        if im.mode in ("RGBA", "LA") or ("transparency" in im.info):
            im = im.convert("RGBA")
            name = "%s_%s_%d.png" % (prefix, str(int(time.time() * 1000))[-8:], idx)
            out = os.path.join(MEDIA, name)
            im.save(out, "PNG")
        else:
            im = im.convert("RGB")
            name = "%s_%s_%d.jpg" % (prefix, str(int(time.time() * 1000))[-8:], idx)
            out = os.path.join(MEDIA, name)
            im.save(out, "JPEG", quality=93)
    return out


def remember(session_key: str, interaction_id: str) -> None:
    if not interaction_id:
        return
    try:
        os.makedirs(DATA, exist_ok=True)
        d = {}
        if os.path.exists(SESSIONS):
            with open(SESSIONS, "r", encoding="utf-8") as f:
                d = json.load(f)
        if not isinstance(d, dict):
            d = {}
        d[str(session_key)[:80]] = {"id": interaction_id, "at": int(time.time())}
        # cap to 60 most recent sessions
        if len(d) > 60:
            for k in sorted(d, key=lambda x: d[x].get("at", 0))[:len(d) - 60]:
                d.pop(k, None)
        with open(SESSIONS, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
    except Exception:
        pass


def recall(session_key: str) -> str:
    try:
        if not os.path.exists(SESSIONS):
            return ""
        with open(SESSIONS, "r", encoding="utf-8") as f:
            d = json.load(f)
        rec = (d or {}).get(str(session_key)[:80]) if isinstance(d, dict) else None
        return str((rec or {}).get("id") or "") if isinstance(rec, dict) else ""
    except Exception:
        return ""


def generate(
    prompt: str,
    images=None,
    previous_interaction_id: str = "",
    aspect_ratio: str = "",
    image_size: str = "",
    background: str = "",
    mime_type: str = "",
    layers: int = 0,
    use_search: bool = False,
    thinking_level: str = "",
    session_key: str = "",
    timeout: int = 300,
) -> dict:
    """Generate or edit an image with Gemini Nano Banana. Never raises on API errors."""
    key = api_key()
    if not key:
        return {"ok": False, "configured": False, "engine": "gemini_nano_banana",
                "error": "GEMINI_API_KEY ไม่ได้ตั้งค่า (ตั้งใน Environment เท่านั้น)"}
    model = model_name()
    text = str(prompt or "").strip()[:4000]
    if not text and not images:
        return {"ok": False, "engine": "gemini_nano_banana", "error": "ต้องระบุคำสั่งหรือภาพต้นฉบับ"}

    inputs = []
    for src in (images or [])[:14]:
        try:
            raw, mime = _load_image(src)
        except Exception as e:
            return {"ok": False, "engine": "gemini_nano_banana", "error": _clean_error(str(e))}
        inputs.append({"type": "image", "mime_type": mime,
                       "data": base64.b64encode(raw).decode("ascii")})
    inputs.append({"type": "text", "text": text})

    body = {"model": model, "input": inputs}
    prev = str(previous_interaction_id or "").strip()
    if prev:
        body["previous_interaction_id"] = prev
    fmt = {"type": "image"}
    if mime_type:
        fmt["mime_type"] = mime_type
    if aspect_ratio:
        fmt["aspect_ratio"] = aspect_ratio
    if image_size:
        fmt["image_size"] = image_size
    if background and not layers:
        fmt["background"] = background
    if len(fmt) > 1 or layers:
        body["response_format"] = fmt
    if use_search:
        body["tools"] = [{"type": "google_search"}]
    if thinking_level:
        body["generation_config"] = {"thinking_level": thinking_level}

    headers = {"x-goog-api-key": key, "Content-Type": "application/json",
               "Api-Revision": API_REVISION}
    resp = None
    last_err = ""
    for attempt in range(3):
        try:
            r = requests.post(API_URL, headers=headers, json=body, timeout=timeout)
            if r.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(1.2 * (attempt + 1))
                continue
            if r.status_code >= 400:
                return {"ok": False, "engine": "gemini_nano_banana", "provider": "Google Gemini API",
                        "model": model, "http_status": r.status_code,
                        "error": _clean_error(r.text)}
            resp = r.json()
            break
        except Exception as e:
            last_err = _clean_error(str(e))
            if attempt < 2:
                time.sleep(0.8 * (attempt + 1))
                continue
    if resp is None:
        return {"ok": False, "engine": "gemini_nano_banana", "provider": "Google Gemini API",
                "model": model, "error": last_err or "ไม่สามารถติดต่อ Gemini Image API ได้"}

    raws = _extract_images(resp)
    if not raws:
        return {"ok": False, "engine": "gemini_nano_banana", "provider": "Google Gemini API",
                "model": model, "error": "โมเดลไม่ได้ส่งภาพกลับมา (" + _clean_error(json.dumps(resp)[:180]) + ")"}
    want = max(1, min(6, int(layers or 1)))
    raws = raws[:want]
    files = []
    for i, raw in enumerate(raws):
        try:
            files.append(_save_image(raw, "nb", i))
        except Exception as e:
            return {"ok": False, "engine": "gemini_nano_banana", "error": _clean_error(str(e))}

    iid = _extract_interaction_id(resp)
    if iid and session_key:
        remember(session_key, iid)
    out = {
        "ok": True,
        "engine": "gemini_nano_banana",
        "provider": "Google Gemini API",
        "model": model,
        "generative_image_model": True,
        "generative_diffusion": False,
        "in_house": False,
        "synthid_watermark": True,
        "edited": bool(images or prev),
        "layers": len(files),
        "interaction_id": iid,
        "file": files[0],
        "file_name": os.path.basename(files[0]),
        "url": "/media/" + os.path.basename(files[0]),
        "files": files,
        "urls": ["/media/" + os.path.basename(f) for f in files],
        "prompt": text[:220],
        "note": "สร้าง/ตัดต่อด้วยโมเดล Google Gemini Nano Banana (บริการภายนอก ไม่ใช่งานอัลกอริทึมในบ้าน; มี SynthID watermark)",
        "request_id": uuid.uuid4().hex[:10],
    }
    try:
        os.makedirs(MEDIA, exist_ok=True)
        manifest = {k: v for k, v in out.items() if k != "request_id"}
        json.dump(manifest, open(out["file"] + ".json", "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
    except Exception:
        pass
    return out


def edit(prompt: str, image=None, **kw) -> dict:
    imgs = []
    if image is not None:
        imgs = image if isinstance(image, (list, tuple)) else [image]
    return generate(prompt, images=imgs, **kw)
