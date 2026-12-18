"""One-Shot Task Runner — สั่งครั้งเดียว ทำจนหน้าสุดท้าย.

This layer turns ONE instruction into a COMPLETE multi-page deliverable:
  PLAN (all pages) → WRITE page 1 → ... → WRITE page N → VERIFY → SAVE

It never stops halfway silently. If a page comes back too short, it forces
continuations before moving on. If the final check fails, it repairs the weak
pages once more and reports `complete: false` honestly instead of pretending.

Design rules:
- No secrets here. LLM credentials come from brain_ensemble / environment.
- Offline-safe import; a missing LLM returns a clear error, not fake content.
- Every run leaves a trace and a saved file.
"""
from __future__ import annotations

import importlib.util
import os
import re
import threading
import time
from collections import deque

_MAX_PAGES = 100
_DEFAULT_MIN_CHARS = 1200
_CONTINUE = (
    "ต่อจากประโยคสุดท้ายที่เขียนไปเลย เขียนต่อจนหน้านี้สมบูรณ์ "
    "ห้ามสรุปซ้ำ ห้ามเริ่มหน้าใหม่ ห้ามพูดว่า 'จบแล้ว' หรือ 'ขอสรุปสั้น ๆ' "
    "ให้เขียน prose ต่อเนื่องอีกอย่างน้อย 600 ตัวอักษร "
    "เติมรายละเอียด ตัวอย่าง บทสนทนา หรือขั้นตอนที่ยังขาด ก่อนปิดท้ายหน้านี้ครับ"
)


def _clip(text, n):
    s = str(text or "")
    return s if len(s) <= n else s[:n]


def _paras(text):
    return [p for p in re.split(r"\n\s*\n", str(text or "")) if p.strip()]


def _slug(text):
    s = re.sub(r"[^\w\u0E00-\u0E7F-]+", "_", str(text or ""), flags=re.UNICODE)
    return (_clip(s.strip("_"), 60) or "task")


def _llm_ready():
    try:
        return importlib.util.find_spec("brain_ensemble") is not None
    except Exception:
        return False


class OneShotTaskRunner:
    """Drive a single instruction from first page to last page."""

    def __init__(self):
        self.last = None
        self.history = deque(maxlen=20)
        self.lock = threading.Lock()

    # ---------- internals ----------

    def _ensemble(self, messages):
        from brain_ensemble import ensemble
        return ensemble(messages)

    def _plan(self, task, pages, outline=None):
        """Return a list of exactly `pages` page titles."""
        sys = (
            "You are a precise document planner. Return JSON only: "
            "{\"pages\":[\"...\",\"...\"]}. Give exactly the requested number of "
            "short page titles in the user's language. No prose, no markdown fence."
        )
        user = "Task: %s\nPages: %d\nOutline: %s" % (
            _clip(task, 4000), pages, _clip(str(outline or ""), 2000)
        )
        try:
            res = self._ensemble([
                {"role": "system", "content": sys},
                {"role": "user", "content": user},
            ])
            if isinstance(res, dict) and res.get("ok"):
                import json
                raw = str(res.get("text") or "")
                m = re.search(r"\{.*\}", raw, re.S)
                if m:
                    data = json.loads(m.group(0))
                    titles = [str(x).strip() for x in (data.get("pages") or []) if str(x).strip()]
                    if len(titles) >= pages:
                        return titles[:pages]
        except Exception:
            pass
        # Deterministic offline fallback — still exactly `pages` entries.
        base = _clip(task, 70)
        return ["%s — ตอนที่ %d" % (base, i + 1) for i in range(pages)]

    def _boost(self, messages, text, min_chars, max_rounds=3):
        t = str(text or "")
        rounds = 0
        while len(t) < min_chars and rounds < max_rounds:
            rounds += 1
            tail = t[-3000:]
            msgs = list(messages)
            msgs.append({"role": "assistant", "content": tail})
            msgs.append({"role": "user", "content": _CONTINUE})
            try:
                res = self._ensemble(msgs)
            except Exception:
                break
            if not isinstance(res, dict) or not res.get("ok"):
                break
            add = str(res.get("text") or "").strip()
            if not add or add in t:
                break
            t = t.rstrip() + "\n\n" + add
        return t, rounds

    def _write_page(self, task, title, idx, total, min_chars, style):
        sys = (
            "[ONE-SHOT TASK — PAGE %d/%d]\n" % (idx, total)
            + "เขียนเนื้อหาหน้านี้ให้สมบูรณ์ในครั้งเดียว ห้ามตอบเป็นโครงร่าง ห้ามสรุปสั้น ๆ "
            "ห้ามใช้ bullet เว้นแต่งานต้องการ ให้เขียนเป็น prose ต่อเนื่องอย่างน้อย %d ตัวอักษร "
            "และอย่างน้อย 6 ย่อหน้า เริ่มจากเนื้อหาหน้านี้เลย ห้ามขึ้นต้นด้วย 'นี่คือคำตอบ' "
            "ห้ามอธิบายว่ากำลังจะเขียน ห้ามแทรกคำเตือน/ลิงก์/เชิงอรรถ "
            "ใช้ชื่อและโครงที่ผู้ใช้ให้เท่านั้น ห้ามเปลี่ยนแปลง ห้ามแต่งข้อเท็จจริง "
            "ถ้าไม่แน่ใจให้เขียนว่า 'ยังไม่มีข้อมูลยืนยัน' แทนการเดา\n" % min_chars
            + ("สไตล์: %s\n" % _clip(style, 500) if style else "")
            + "หัวข้อหน้านี้: %s\nงานทั้งหมด: %s" % (_clip(title, 300), _clip(task, 3000))
        )
        messages = [
            {"role": "system", "content": sys},
            {"role": "user", "content": "เริ่มเขียนหน้า %d จากทั้งหมด %d ครับ" % (idx, total)},
        ]
        try:
            res = self._ensemble(messages)
        except Exception as e:
            return "", 0, _clip(str(e), 200)
        if not isinstance(res, dict) or not res.get("ok"):
            return "", 0, _clip(str(res.get("error")) if isinstance(res, dict) else "ensemble failed", 200)
        text = str(res.get("text") or "")
        text, rounds = self._boost(messages, text, min_chars)
        return text, rounds, ""

    def _save(self, task, pages, document):
        base = os.path.join(os.getcwd(), "data", "one_shot")
        try:
            os.makedirs(base, exist_ok=True)
            path = os.path.join(base, "%s_%d.md" % (_slug(task), int(time.time())))
            head = "# %s\n\nเขียนโดย Zyphere One-Shot Runner — %d หน้า\n\n---\n\n" % (
                _clip(task, 200), len(pages)
            )
            body = "\n\n".join(
                "## หน้า %d — %s\n\n%s" % (i, p["title"], p["text"])
                for i, p in enumerate(pages, 1)
            )
            with open(path, "w", encoding="utf-8") as f:
                f.write(head + body + "\n")
            return path
        except Exception as e:
            return "save_error: " + _clip(str(e), 200)

    # ---------- public API ----------

    def run(self, task, pages=10, min_chars_per_page=_DEFAULT_MIN_CHARS,
            outline=None, style=None):
        task = str(task or "").strip()
        if not task:
            return {"ok": False, "error": "missing task"}
        if not _llm_ready():
            return {"ok": False, "error": "no AI keys configured in brain_ensemble"}
        try:
            pages = max(1, min(int(pages or 10), _MAX_PAGES))
            min_chars = max(300, min(int(min_chars_per_page or _DEFAULT_MIN_CHARS), 10000))
        except Exception:
            return {"ok": False, "error": "invalid pages/min_chars_per_page"}

        started = time.time()
        titles = self._plan(task, pages, outline)
        written = []
        errors = []
        for i, title in enumerate(titles, 1):
            text, rounds, err = self._write_page(task, title, i, pages, min_chars, style)
            if err:
                errors.append({"page": i, "error": err})
            written.append({
                "page": i,
                "title": title,
                "text": text,
                "chars": len(text),
                "boosted": rounds,
                "ok": bool(text.strip()),
            })

        # Repair pass: one extra continuation for any page that is too short.
        repaired = []
        for p in written:
            if not p["ok"] or p["chars"] >= min_chars:
                continue
            msgs = [
                {"role": "system", "content": "เขียนต่อให้หน้านี้สมบูรณ์ ห้ามสรุปซ้ำ ห้ามเริ่มเรื่องใหม่ครับ"},
                {"role": "user", "content": _clip(p["text"], 3000)},
                {"role": "user", "content": _CONTINUE},
            ]
            try:
                res = self._ensemble(msgs)
                if isinstance(res, dict) and res.get("ok"):
                    add = str(res.get("text") or "").strip()
                    if add and add not in p["text"]:
                        p["text"] = p["text"].rstrip() + "\n\n" + add
                        p["chars"] = len(p["text"])
                        p["boosted"] += 1
                        repaired.append(p["page"])
            except Exception:
                pass

        complete = bool(written) and all(p["ok"] and p["chars"] >= min_chars * 0.6
                                         for p in written) and not any(
            e["page"] in [p["page"] for p in written if not p["ok"]] for e in errors
        )
        document = "\n\n".join(
            "## หน้า %d — %s\n\n%s" % (p["page"], p["title"], p["text"])
            for p in written
        )
        saved = self._save(task, written, document)
        result = {
            "ok": complete,
            "complete": complete,
            "task": _clip(task, 400),
            "pages_requested": pages,
            "pages_done": len(written),
            "pages_ok": sum(1 for p in written if p["ok"]),
            "total_chars": len(document),
            "min_chars_per_page": min_chars,
            "repaired_pages": repaired,
            "errors": errors,
            "elapsed_sec": round(time.time() - started, 2),
            "saved_path": saved,
            "document": document,
            "pages": [{
                "page": p["page"], "title": p["title"], "chars": p["chars"],
                "boosted": p["boosted"], "ok": p["ok"]
            } for p in written],
        }
        with self.lock:
            self.last = result
            self.history.append({k: v for k, v in result.items() if k != "document"})
        return result

    def status(self):
        with self.lock:
            if not self.last:
                return {"ok": False, "error": "no run yet", "ready": _llm_ready()}
            return {
                "ok": True,
                "ready": _llm_ready(),
                "complete": self.last["complete"],
                "pages_done": self.last["pages_done"],
                "pages_ok": self.last["pages_ok"],
                "total_chars": self.last["total_chars"],
                "elapsed_sec": self.last["elapsed_sec"],
                "saved_path": self.last["saved_path"],
                "runs": len(self.history),
            }
