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
import json
import os
import re
import threading
import time
import uuid
from collections import deque

_MAX_PAGES = 100
_DEFAULT_MIN_CHARS = 1200
_BOOK_RE = re.compile(
    r"(ตำรา|หนังสือ|บทความ|คู่มือ|คอร์ส|หลักสูตร|บทเรียน|e-?book|ebook|textbook|manual|guide|course|lesson|chapter|บทที่|รายงานเชิงลึก|whitepaper)",
    re.I,
)
_CONTINUE = (
    "ต่อจากประโยคสุดท้ายที่เขียนไปเลย เขียนต่อจนหน้านี้สมบูรณ์ "
    "ห้ามสรุปซ้ำ ห้ามเริ่มหน้าใหม่ ห้ามพูดว่า 'จบแล้ว' หรือ 'ขอสรุปสั้น ๆ' "
    "ให้เขียนต่อเนื่องอีกอย่างน้อย 800 ตัวอักษร "
    "เติมรายละเอียดเชิงลึก ตัวอย่างจริง ขั้นตอน เหตุผล ข้อควรระวัง และกรณีศึกษาให้ครบ "
    "ถ้าเป็นตำรา/บทความให้มีคำอธิบายชัดเจนเหมือนผู้เชี่ยวชาญสอนผู้อ่าน ก่อนปิดท้ายหน้านี้"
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


def _is_book_task(task, style=None):
    t = str(task or "") + " " + str(style or "")
    return bool(_BOOK_RE.search(t))


_BOOK_DEPTH_RE = re.compile(r"(ตำรา|หนังสือ|textbook|ebook|e-book)", re.I)


def _normalize_params(task, pages=10, min_chars_per_page=_DEFAULT_MIN_CHARS, style=None):
    """Normalise page/length limits with a professional depth floor for books."""
    try:
        pages = max(1, min(int(pages or 10), _MAX_PAGES))
        min_chars = max(300, min(int(min_chars_per_page or _DEFAULT_MIN_CHARS), 10000))
    except Exception:
        return None, None
    if _is_book_task(task, style):
        min_chars = max(min_chars, 1800)
        # Only expand the default 10-page request for deep book work; respect
        # an explicit page count so the user stays in control.
        if _BOOK_DEPTH_RE.search(str(task or "")) and int(pages or 10) == 10:
            pages = max(pages, 6)
    return pages, min_chars


class OneShotTaskRunner:
    """Drive a single instruction from first page to last page."""

    def __init__(self, state_path=None):
        self.last = None
        self.history = deque(maxlen=20)
        self.jobs = {}
        self.lock = threading.Lock()
        base = os.path.join(os.getcwd(), "data")
        self.state_path = state_path or os.path.join(base, "one_shot_jobs.json")
        self._load_state()

    # ---------- persistence ----------

    def _load_state(self):
        try:
            if not os.path.exists(self.state_path):
                return
            with open(self.state_path, "r", encoding="utf-8") as f:
                data = json.load(f) or {}
            jobs = data.get("jobs") or {}
            if isinstance(jobs, dict):
                # interrupted jobs from previous process are marked paused
                for jid, job in jobs.items():
                    if isinstance(job, dict) and job.get("status") in ("queued", "planning", "writing", "repairing"):
                        job["status"] = "paused"
                        job["error"] = (job.get("error") or "") or "interrupted_before_restart"
                        job["updated_at"] = int(time.time())
                self.jobs = jobs
            hist = data.get("history") or []
            if isinstance(hist, list):
                self.history = deque(hist[-20:], maxlen=20)
            last = data.get("last")
            if isinstance(last, dict):
                self.last = last
        except Exception:
            pass

    def _save_state(self):
        try:
            os.makedirs(os.path.dirname(self.state_path), exist_ok=True)
            with self.lock:
                jobs = {}
                for jid, job in self.jobs.items():
                    if not isinstance(job, dict):
                        continue
                    j = dict(job)
                    # keep persisted state small
                    res = j.get("result")
                    if isinstance(res, dict):
                        j["result"] = {k: v for k, v in res.items() if k != "document"}
                    jobs[jid] = j
                data = {
                    "jobs": jobs,
                    "history": list(self.history)[-20:],
                    "last": ({k: v for k, v in self.last.items() if k != "document"} if isinstance(self.last, dict) else None),
                    "updated_at": int(time.time()),
                }
            tmp = self.state_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.state_path)
        except Exception:
            pass

    # ---------- internals ----------

    def _ensemble(self, messages):
        from brain_ensemble import ensemble
        return ensemble(messages)

    def _plan(self, task, pages, outline=None, style=None):
        """Return a list of exactly `pages` page titles."""
        book_mode = _is_book_task(task, style)
        sys = (
            "You are a senior book/technical author and precise document planner. "
            "Return JSON only: {\"pages\":[\"...\",\"...\"]}. Give exactly the "
            "requested number of chapter/page titles in the user's language. "
            "Titles must cover concepts, examples, practice and pitfalls in a "
            "progressive professional sequence. No prose, no markdown fence."
            if book_mode else
            "You are a precise document planner. Return JSON only: "
            "{\"pages\":[\"...\",\"...\"]}. Give exactly the requested number of "
            "short page titles in the user's language. No prose, no markdown fence."
        )
        user = "Task: %s\nPages: %d\nOutline: %s\nStyle: %s" % (
            _clip(task, 4000), pages, _clip(str(outline or ""), 2000), _clip(style or "", 500)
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
        if book_mode:
            return ["%s — บทที่ %d" % (base, i + 1) for i in range(pages)]
        return ["%s — ตอนที่ %d" % (base, i + 1) for i in range(pages)]

    def _boost(self, messages, text, min_chars, max_rounds=4):
        t = str(text or "")
        rounds = 0
        while len(t) < min_chars and rounds < max_rounds:
            rounds += 1
            tail = t[-3500:]
            msgs = list(messages)
            msgs.append({"role": "assistant", "content": tail})
            msgs.append({"role": "user", "content": _CONTINUE + " (เป้าหมายอย่างน้อย %d ตัวอักษรในหน้านี้)" % int(min_chars)})
            try:
                res = self._ensemble(msgs)
            except Exception:
                break
            if not isinstance(res, dict) or not res.get("ok"):
                break
            add = str(res.get("text") or "").strip()
            if not add or add in t or len(add) < 80:
                break
            t = t.rstrip() + "\n\n" + add
        return t, rounds

    def _write_page(self, task, title, idx, total, min_chars, style):
        book_mode = _is_book_task(task, style)
        min_chars_eff = max(min_chars, 2200 if book_mode else min_chars)
        min_paras = 10 if book_mode else 8
        sys = (
            "[ONE-SHOT TASK — PAGE %d/%d]\n" % (idx, total)
            + "คุณคือนักเขียน/ผู้เชี่ยวชาญระดับมืออาชีพ เขียนเนื้อหาหน้านี้ให้สมบูรณ์ในครั้งเดียว ห้ามตอบเป็นโครงร่าง ห้ามสรุปสั้น ๆ "
            "ห้ามใช้ bullet/list ยกเว้นผู้ใช้สั่งชัดเจน ให้เขียนเป็นบทความ prose ต่อเนื่องลึก มีการอธิบายเหตุผล ตัวอย่าง ขั้นตอน และข้อควรระวัง "
            "เขียนอย่างน้อย %d ตัวอักษร และอย่างน้อย %d ย่อหน้า (แต่ละย่อหน้าควรมีเนื้อหาจริง ไม่ใช่ประโยคสั้น ๆ) "
            "เริ่มจากเนื้อหาหน้านี้เลย ห้ามขึ้นต้นด้วย 'นี่คือคำตอบ' ห้ามอธิบายว่ากำลังจะเขียน ห้ามเกริ่นแบบ AI "
            "ห้ามแทรกลิงก์/เชิงอรรถ/คำเตือนระบบ ใช้ชื่อและโครงที่ผู้ใช้ให้เท่านั้น ห้ามเปลี่ยนชื่อสำคัญ "
            "ถ้าเป็นเนื้อหาเชิงข้อเท็จจริงและไม่แน่ใจให้ระบุว่า 'ยังไม่มีข้อมูลยืนยัน' แทนการเดา "
            "ถ้าเป็นตำรา/หนังสือ/บทความ ต้องเขียนให้สอนผู้อ่านเข้าใจจริง เหมือนตำรามืออาชีพ มีบทนำย่อย แนวคิดหลัก เหตุผล ตัวอย่าง การประยุกต์ และสรุปเชิงปฏิบัติในเนื้อหา (ไม่ใช่หัวข้อรายการ)\n" % (min_chars_eff, min_paras)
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
        text, rounds = self._boost(messages, text, min_chars_eff, max_rounds=5 if book_mode else 4)
        return text, rounds, ""

    def _save(self, task, pages, document, path=None):
        base = os.path.join(os.getcwd(), "data", "one_shot")
        try:
            os.makedirs(base, exist_ok=True)
            path = path or os.path.join(base, "%s_%d.md" % (_slug(task), int(time.time())))
            head = "# %s\n\nเขียนโดย Zyphere One-Shot Runner — %d หน้า\n\n---\n\n" % (
                _clip(task, 200), len(pages)
            )
            body = "\n\n".join(
                "## หน้า %d — %s\n\n%s" % (p.get("page", i), p.get("title", ""), p.get("text", ""))
                for i, p in enumerate(pages, 1)
            )
            with open(path, "w", encoding="utf-8") as f:
                f.write(head + body + "\n")
            return path
        except Exception as e:
            return "save_error: " + _clip(str(e), 200)

    def _update_job(self, job_id, **fields):
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return
            job.update(fields)
            job["updated_at"] = int(time.time())
        self._save_state()

    def cancel(self, job_id):
        with self.lock:
            job = self.jobs.get(str(job_id))
            if not job:
                return {"ok": False, "error": "job not found"}
            if job.get("status") in ("done", "done_with_issues", "error", "cancelled"):
                return {"ok": True, "job_id": str(job_id), "status": job.get("status"), "already": True}
            job["cancel_requested"] = True
            job["status"] = "cancelling"
            job["updated_at"] = int(time.time())
        self._save_state()
        return {"ok": True, "job_id": str(job_id), "status": "cancelling"}

    # ---------- public API ----------

    def run(self, task, pages=10, min_chars_per_page=_DEFAULT_MIN_CHARS,
            outline=None, style=None, job_id=None):
        task = str(task or "").strip()
        if not task:
            return {"ok": False, "error": "missing task"}
        if not _llm_ready():
            return {"ok": False, "error": "no AI keys configured in brain_ensemble"}
        pages, min_chars = _normalize_params(task, pages, min_chars_per_page, style)
        if pages is None:
            return {"ok": False, "error": "invalid pages/min_chars_per_page"}
        # Book/textbook/article tasks get a professional depth floor automatically.

        started = time.time()
        # resume support: if job already has partial pages, continue
        resume_from = 0
        written = []
        errors = []
        titles = None
        saved_path = None
        if job_id:
            with self.lock:
                j = dict(self.jobs.get(job_id) or {})
            titles = j.get("titles") or None
            written = list(j.get("pages_data") or [])
            errors = list(j.get("errors") or [])
            saved_path = j.get("saved_path")
            # prefer stored params when resuming
            if j.get("pages_requested"):
                try:
                    pages = max(1, min(int(j.get("pages_requested") or pages), _MAX_PAGES))
                except Exception:
                    pass
            if j.get("min_chars_per_page"):
                try:
                    min_chars = max(300, min(int(j.get("min_chars_per_page") or min_chars), 10000))
                except Exception:
                    pass
            if not outline and j.get("outline"):
                outline = j.get("outline")
            if not style and j.get("style"):
                style = j.get("style")
            resume_from = len([p for p in written if isinstance(p, dict)])
            if not saved_path:
                base = os.path.join(os.getcwd(), "data", "one_shot")
                os.makedirs(base, exist_ok=True)
                saved_path = os.path.join(base, "%s_%s.md" % (_slug(task), str(job_id)[:12]))
            self._update_job(job_id, status="planning", progress=round(0.02 + (0.8 * resume_from / max(1, pages)), 3),
                             pages_done=resume_from, pages_total=pages,
                             task=_clip(task,400), min_chars_per_page=min_chars, saved_path=saved_path)
        if not titles:
            titles = self._plan(task, pages, outline, style)
        if job_id:
            self._update_job(job_id, titles=list(titles), pages_total=len(titles), saved_path=saved_path)
        for i, title in enumerate(titles, 1):
            if i <= resume_from:
                continue
            # cooperative cancel
            if job_id:
                with self.lock:
                    j = self.jobs.get(job_id) or {}
                    if j.get("cancel_requested"):
                        self._update_job(job_id, status="cancelled", progress=1.0, cancelled_at=int(time.time()))
                        return {"ok": False, "cancelled": True, "job_id": job_id, "pages_done": len(written)}
            if job_id:
                self._update_job(job_id, status="writing", current_page=i, current_title=_clip(title, 120),
                                 progress=round(0.05 + (0.8 * (i - 1) / max(1, pages)), 3))
            text, rounds, err = self._write_page(task, title, i, pages, min_chars, style)
            if err:
                errors.append({"page": i, "error": err})
            row = {
                "page": i,
                "title": title,
                "text": text,
                "chars": len(text),
                "paras": len(_paras(text)),
                "boosted": rounds,
                "ok": bool(text.strip()),
            }
            written.append(row)
            if job_id:
                # incremental save for resume
                try:
                    doc = "\n\n".join("## หน้า %d — %s\n\n%s" % (p["page"], p["title"], p["text"]) for p in written)
                    saved_path = self._save(task, written, doc, path=saved_path)
                except Exception:
                    pass
                self._update_job(job_id, pages_done=i, last_page_ok=bool(text.strip()),
                                 progress=round(0.05 + (0.8 * i / max(1, pages)), 3),
                                 pages_data=written, titles=list(titles), errors=errors,
                                 saved_path=saved_path)

        # Repair pass: one extra continuation for any page that is too short.
        book_mode = _is_book_task(task, style)
        accept_ratio = 0.8 if book_mode else 0.6
        min_accept = int(min_chars * accept_ratio)
        repaired = []
        for p in written:
            if not p["ok"] or p["chars"] >= min_accept:
                continue
            if job_id:
                self._update_job(job_id, status="repairing", current_page=p["page"],
                                 current_title=_clip(p["title"], 120), progress=0.9)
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

        complete = bool(written) and all(p["ok"] and p["chars"] >= min_accept
                                         for p in written) and not any(
            e["page"] in [p["page"] for p in written if not p["ok"]] for e in errors
        )
        document = "\n\n".join(
            "## หน้า %d — %s\n\n%s" % (p["page"], p["title"], p["text"])
            for p in written
        )
        saved = self._save(task, written, document, path=saved_path)
        book_html_path = ""
        try:
            import book_typesetter as BT
            html = BT.typeset_document(document, task, with_audio=True)
            base = os.path.join(os.getcwd(), "data", "one_shot")
            os.makedirs(base, exist_ok=True)
            book_html_path = os.path.splitext(saved)[0] + ".html" if saved and not str(saved).startswith("save_error") else os.path.join(base, _slug(task) + "_" + str(int(time.time())) + ".html")
            with open(book_html_path, "w", encoding="utf-8") as bf:
                bf.write(html)
        except Exception:
            book_html_path = ""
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
            "book_html_path": book_html_path,
            "document": document,
            "pages": [{
                "page": p["page"], "title": p["title"], "chars": p["chars"],
                "paras": p.get("paras", 0), "boosted": p["boosted"], "ok": p["ok"]
            } for p in written],
        }
        with self.lock:
            self.last = result
            self.history.append({k: v for k, v in result.items() if k != "document"})
            if job_id and job_id in self.jobs:
                self.jobs[job_id].update({
                    "status": "done" if complete else "done_with_issues",
                    "complete": complete,
                    "progress": 1.0,
                    "pages_done": len(written),
                    "pages_ok": sum(1 for p in written if p["ok"]),
                    "total_chars": len(document),
                    "saved_path": saved,
                    "elapsed_sec": result["elapsed_sec"],
                    "errors": errors,
                    "result": result,
                    "updated_at": int(time.time()),
                })
        self._save_state()
        return result

    def start(self, task, pages=10, min_chars_per_page=_DEFAULT_MIN_CHARS,
              outline=None, style=None):
        task = str(task or "").strip()
        if not task:
            return {"ok": False, "error": "missing task"}
        if not _llm_ready():
            return {"ok": False, "error": "no AI keys configured in brain_ensemble"}
        pages, min_chars = _normalize_params(task, pages, min_chars_per_page, style)
        if pages is None:
            return {"ok": False, "error": "invalid pages/min_chars_per_page"}
        job_id = uuid.uuid4().hex[:12]
        job = {
            "ok": True,
            "job_id": job_id,
            "status": "queued",
            "progress": 0.0,
            "task": _clip(task, 400),
            "pages_requested": pages,
            "min_chars_per_page": min_chars,
            "outline": _clip(outline, 4000) if outline else None,
            "style": _clip(style, 1000) if style else None,
            "pages_done": 0,
            "pages_ok": 0,
            "complete": False,
            "created_at": int(time.time()),
            "updated_at": int(time.time()),
        }
        with self.lock:
            self.jobs[job_id] = job
        self._save_state()

        def _worker():
            try:
                self.run(task, pages, min_chars, outline, style, job_id=job_id)
            except Exception as e:
                self._update_job(job_id, status="error", error=_clip(e, 300), progress=1.0)

        t = threading.Thread(target=_worker, daemon=True, name="one-shot-%s" % job_id)
        t.start()
        return dict(job)

    def _public_job(self, job):
        j = dict(job or {})
        r = j.get("result")
        if isinstance(r, dict):
            j["result"] = {k: v for k, v in r.items() if k != "document"}
        # don't dump full page texts in status listing
        if "pages_data" in j:
            pd = j.get("pages_data") or []
            j["pages_data"] = [{"page": p.get("page"), "title": p.get("title"), "chars": p.get("chars"), "paras": p.get("paras", 0), "ok": p.get("ok"), "boosted": p.get("boosted")} for p in pd if isinstance(p, dict)]
        return j

    def job_status(self, job_id=None):
        with self.lock:
            if job_id:
                job = self.jobs.get(str(job_id))
                if not job:
                    return {"ok": False, "error": "job not found"}
                return {"ok": True, "job": self._public_job(job)}
            jobs = []
            for j in list(self.jobs.values())[-20:]:
                jobs.append(self._public_job(j))
            return {"ok": True, "jobs": list(reversed(jobs)), "count": len(self.jobs)}

    def job_result(self, job_id):
        with self.lock:
            job = self.jobs.get(str(job_id))
            if not job:
                return {"ok": False, "error": "job not found"}
            r = job.get("result")
            if not isinstance(r, dict):
                return {"ok": False, "error": "job not finished", "job": {k: v for k, v in job.items() if k != "result"}}
            return dict(r)

    def resume(self, job_id):
        with self.lock:
            job = self.jobs.get(str(job_id))
            if not job:
                return {"ok": False, "error": "job not found"}
            if job.get("status") in ("queued", "planning", "writing", "repairing"):
                return {"ok": True, "job_id": str(job_id), "status": job.get("status"), "already_running": True}
            if job.get("status") in ("done", "done_with_issues"):
                return {"ok": True, "job_id": str(job_id), "status": job.get("status"), "already_done": True}
            # paused/cancelled/error can be resumed
            job["cancel_requested"] = False
            job["status"] = "queued"
            job["updated_at"] = int(time.time())
            task = job.get("task") or ""
            pages = int(job.get("pages_requested") or 10)
            min_chars = int(job.get("min_chars_per_page") or _DEFAULT_MIN_CHARS)
            outline = job.get("outline")
            style = job.get("style")
            jid = str(job_id)
        self._save_state()

        def _worker():
            try:
                self.run(task, pages, min_chars, outline, style, job_id=jid)
            except Exception as e:
                self._update_job(jid, status="error", error=_clip(e, 300), progress=1.0)

        t = threading.Thread(target=_worker, daemon=True, name="one-shot-resume-%s" % jid)
        t.start()
        return {"ok": True, "job_id": jid, "status": "queued", "resumed": True}

    def status(self):
        with self.lock:
            running = [j for j in self.jobs.values() if j.get("status") in ("queued", "planning", "writing", "repairing", "cancelling")]
            paused = [j for j in self.jobs.values() if j.get("status") == "paused"]
            base = {"ok": True, "ready": _llm_ready(), "running_jobs": len(running), "paused_jobs": len(paused), "jobs": len(self.jobs)}
            # expose active job progress for UI transparency
            active = running[-1] if running else (paused[-1] if paused else None)
            if active:
                pages = active.get("pages") or []
                pages_done = active.get("pages_done") or len([p for p in pages if str(p.get("text") or "").strip()])
                pages_target = active.get("pages") or active.get("pages_total") or 0
                total_chars = active.get("total_chars") or sum(len(str(p.get("text") or "")) for p in pages)
                pct = int((pages_done / pages_target) * 100) if pages_target else 0
                base.update({
                    "active_job": active.get("job_id"),
                    "active_status": active.get("status"),
                    "progress": {"pages_done": pages_done, "pages_target": pages_target, "percent": pct, "total_chars": total_chars, "current_page": active.get("current_page")},
                })
            if not self.last:
                return {**base, "complete": None, "pages_done": 0, "pages_ok": 0, "total_chars": 0}
            return {
                **base,
                "complete": self.last["complete"],
                "pages_done": self.last["pages_done"],
                "pages_ok": self.last["pages_ok"],
                "total_chars": self.last["total_chars"],
                "elapsed_sec": self.last["elapsed_sec"],
                "saved_path": self.last["saved_path"],
                "runs": len(self.history),
                "last_job": (running[-1]["job_id"] if running else (paused[-1]["job_id"] if paused else None)),
            }
