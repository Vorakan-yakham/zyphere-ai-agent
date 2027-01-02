"""Zyphere Autonomous Thinking Engine.

This is the "คิดเองเป็น / คิดเองได้" layer: Zyphere does not wait for a user
prompt before it thinks. On a timer (or when explicitly triggered) it:

  1. OBSERVE   - read goals, watchlist, knowledge gaps and curiosities
  2. WONDER    - turn those observations into self-generated questions
  3. PRIORITISE- score by value, uncertainty and repetition
  4. THINK     - run the Multi-Agent pipeline (Planner -> ... -> Synthesizer)
  5. CRITIQUE  - attack its own answer with AdvancedReasoningEngine.critique()
  6. REFLECT   - decide whether the answer is good enough to keep
  7. LEARN     - store accepted insights back into the knowledge base (deduped)
  8. REPEAT    - daemon thread, with a safe interval and optional cycle limit

Design rules:
- No secret is stored here. Credentials are read from environment only.
- Offline by default: knowledge + repo sources, LLM disabled unless requested.
- Every cycle returns a trace; nothing is hidden.
- Safety gate rejects harmful questions before any reasoning happens.
"""
from __future__ import annotations

import os
import re
import threading
import time
from collections import deque

_BLOCK = ("พนัน", "casino", "gambling", "บาคาร่า", "สล็อต",
          "ผิดกฎหมาย", "ฆ่า", "ระเบิด", "self-harm")
_TOKEN_RE = re.compile(r"[A-Za-z0-9\u0E00-\u0E7F]{2,}", re.UNICODE)


def _env_bool(name, default=False):
    raw = os.environ.get(name, "")
    if not raw:
        return default
    return str(raw).strip().lower() not in ("0", "false", "no", "off", "none")


def _clip(text, limit=600):
    return " ".join(str(text or "").split())[:limit]


def _tok(text):
    return set(t.lower() for t in _TOKEN_RE.findall(str(text or "")))


def _topic_key(text):
    return "_".join(sorted(_tok(text)))[:200] or _clip(text, 80).casefold()


class AutonomousMind:
    """Self-initiated thinking loop built on top of the existing AI stack."""

    def __init__(self, multi_agent=None, reasoning=None, knowledge=None, safety=None,
                 observe_fn=None, learn_fn=None, improve_fn=None, interval=None, initial_delay=None,
                 max_cycles=None, max_questions=None, use_llm=None, sources=None,
                 confidence_min=None, critique_min=None):
        self.multi_agent = multi_agent
        self.reasoning = reasoning
        self.knowledge = knowledge
        self.safety = safety
        self.observe_fn = observe_fn
        self.learn_fn = learn_fn
        self.improve_fn = improve_fn

        self.enabled = _env_bool("AUTONOMOUS_THINKING", True)
        self.use_llm = _env_bool("AUTONOMOUS_USE_LLM", False) if use_llm is None else bool(use_llm)
        raw_sources = sources if sources is not None else [
            s.strip() for s in os.environ.get("AUTONOMOUS_SOURCES", "knowledge,repo,web,academic,wikipedia").split(",")
            if s.strip()
        ]
        self.sources = list(raw_sources or ["knowledge", "repo", "web", "academic", "wikipedia"])
        self.interval = max(30, int(interval or os.environ.get("AUTONOMOUS_INTERVAL_SEC", "120") or 120))
        self._discover_cache = {"t": 0, "items": []}
        self._discover_every = max(120, int(os.environ.get("AUTONOMOUS_DISCOVER_SEC", "600") or 600))
        self.initial_delay = max(0, int(initial_delay if initial_delay is not None
                                        else os.environ.get("AUTONOMOUS_INITIAL_DELAY_SEC", "0") or 0))
        self.max_cycles = int(max_cycles if max_cycles is not None
                              else os.environ.get("AUTONOMOUS_MAX_CYCLES", "0") or 0)
        self.max_questions = max(1, min(10, int(max_questions or os.environ.get("AUTONOMOUS_MAX_QUESTIONS", os.environ.get("AUTONOMOUS_QUESTIONS_PER_CYCLE", "3")) or 3)))
        self.confidence_min = float(confidence_min if confidence_min is not None
                                    else os.environ.get("AUTONOMOUS_CONFIDENCE_MIN", "0.55") or 0.55)
        self.critique_min = float(critique_min if critique_min is not None
                                  else os.environ.get("AUTONOMOUS_CRITIQUE_MIN", "60") or 60)
        self.learn_enabled = _env_bool("AUTONOMOUS_LEARN", True)
        self._min_interval = max(15, int(os.environ.get("AUTONOMOUS_MIN_INTERVAL_SEC", "30") or 30))
        self._max_interval = max(self.interval, int(os.environ.get("AUTONOMOUS_MAX_INTERVAL_SEC", "900") or 900))
        self._departments = [d.strip() for d in os.environ.get(
            "AUTONOMOUS_DEPARTMENTS",
            "news,technology,law,safety,writing,system_quality,knowledge,product"
        ).split(",") if d.strip()] or ["news", "technology", "law", "safety", "writing", "system_quality"]
        self._dept_index = 0
        self._dept_stats = {d: {"runs": 0, "learned": 0, "last_confidence": None, "last_topic": None, "last_at": None} for d in self._departments}
        self.last_eval = None

        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread = None
        self._queue = deque(maxlen=50)
        self._history = deque(maxlen=50)
        self._seen = {}
        self._learning = False
        self.running = False
        self.cycles = 0
        self.last_cycle = None

    # --------------------------------------------------------------- status
    def status(self):
        with self._lock:
            return {
                "ok": True,
                "enabled": self.enabled,
                "running": bool(self.running and self._thread and self._thread.is_alive()),
                "interval_sec": self.interval,
                "min_interval_sec": self._min_interval,
                "max_interval_sec": self._max_interval,
                "initial_delay_sec": self.initial_delay,
                "max_cycles": self.max_cycles,
                "questions_per_cycle": self.max_questions,
                "use_llm": self.use_llm,
                "sources": self.sources,
                "departments": list(self._departments),
                "department_stats": {k: dict(v) for k, v in self._dept_stats.items()},
                "learn_enabled": self.learn_enabled,
                "confidence_min": self.confidence_min,
                "critique_min": self.critique_min,
                "cycles_completed": self.cycles,
                "queued_questions": len(self._queue),
                "history": list(self._history)[-5:],
                "last_cycle": self.last_cycle,
                "last_eval": self.last_eval,
                "components": {
                    "multi_agent": bool(self.multi_agent),
                    "reasoning": bool(self.reasoning),
                    "knowledge": bool(self.knowledge),
                    "safety": bool(self.safety),
                    "observe": callable(self.observe_fn),
                    "learn": callable(self.learn_fn),
                },
                "version": "autonomous-thinking-1.1",
            }

    # --------------------------------------------------------------- trigger
    def queue(self, item):
        """Manually give Zyphere something to think about later."""
        if isinstance(item, dict):
            topic = _clip(item.get("topic") or item.get("title") or item.get("question"), 200)
            question = _clip(item.get("question") or item.get("text") or topic, 1200)
            kind = _clip(item.get("kind") or item.get("source") or "manual", 40)
            priority = float(item.get("priority") or 5)
        else:
            topic = _clip(item, 200)
            question = topic
            kind, priority = "manual", 5
        if not topic:
            return {"ok": False, "error": "missing topic"}
        entry = {"topic": topic, "question": question, "kind": kind,
                 "priority": priority, "t": int(time.time())}
        with self._lock:
            for old in self._queue:
                if _topic_key(old.get("topic")) == _topic_key(topic):
                    old.update(entry)
                    return {"ok": True, "queued": True, "updated": True}
            self._queue.append(entry)
        return {"ok": True, "queued": True, "updated": False}

    # -------------------------------------------------------------- observe
    def _observe(self):
        if not callable(self.observe_fn):
            return {}
        try:
            obs = self.observe_fn()
        except Exception as e:
            return {"observe_error": _clip(e, 200)}
        return obs if isinstance(obs, dict) else {"raw": _clip(obs, 2000)}

    # -------------------------------------------------------------- wonder
    def _candidates(self, obs):
        out = []

        for g in (obs.get("goals") or [])[:8]:
            if not isinstance(g, dict) or g.get("done"):
                continue
            title = _clip(g.get("title"), 200)
            if not title:
                continue
            steps = [s.get("text") for s in (g.get("steps") or [])
                     if isinstance(s, dict) and not s.get("done")]
            q = ("เป้าหมาย '%s' จะบรรลุได้อย่างไร? อุปสรรค/ทางเลือกที่ควรตรวจสอบคืออะไร?" % title)
            if steps:
                q += " ขั้นตอนที่ยังไม่เสร็จ: " + ", ".join(_clip(s, 120) for s in steps[:3])
            out.append({"topic": title, "question": _clip(q, 1200), "kind": "goal", "priority": 8})

        for w in (obs.get("watch") or [])[:8]:
            if not isinstance(w, dict):
                continue
            topic = _clip(w.get("topic"), 200)
            if not topic:
                continue
            note = _clip(w.get("notes"), 160)
            q = ("มีข้อมูลใหม่หรือการเปลี่ยนแปลงใดเกี่ยวกับ '%s' ที่ควรอัปเดตความรู้?" % topic)
            if note:
                q += " บันทึกเดิม: " + note
            out.append({"topic": topic, "question": _clip(q, 1200), "kind": "watch", "priority": 6})

        for k in (obs.get("knowledge_gaps") or [])[:8]:
            if not isinstance(k, dict):
                continue
            topic = _clip(k.get("topic"), 200)
            if not topic:
                continue
            steps = k.get("next_steps") or []
            q = ("ควรตรวจสอบหรือเสริมหลักฐานอะไรเพิ่มเติมสำหรับ '%s'?" % topic)
            if steps:
                q += " ที่ควรตรวจ: " + ", ".join(_clip(str(s), 120) for s in steps[:3])
            out.append({"topic": topic, "question": _clip(q, 1200), "kind": "gap", "priority": 9})

        for c in (obs.get("curiosities") or [])[:5]:
            question = ((c.get("q") or c.get("need") or c.get("question"))
                        if isinstance(c, dict) else str(c))
            question = _clip(question, 1200)
            if question:
                out.append({"topic": _clip(question, 200), "question": question,
                            "kind": "curiosity", "priority": 5})

        # learn from real chat/questions the system has seen (self-learning from use)
        for c in (obs.get("recent_questions") or [])[:6]:
            if isinstance(c, dict):
                t = _clip(c.get("topic") or c.get("question"), 200)
                q = _clip(c.get("question") or t, 1200)
            else:
                t = _clip(c, 200)
                q = t
            if t and len(t) >= 6:
                out.append({
                    "topic": t,
                    "question": "สรุปคำตอบที่ถูกต้อง ตรวจสอบได้ และควรจำไว้สำหรับคำถามนี้: %s" % (q or t),
                    "kind": "chat_learning", "priority": 6,
                })

        with self._lock:
            queued = list(self._queue)
        out.extend(queued)

        # Self-seed: if nothing to think about, deepen/verify existing knowledge
        # or use safe default study topics so the system never sits idle.
        if not out:
            out.extend(self._self_seed_candidates(obs))

        # Dedupe by token signature and penalise recently-thought topics.
        seen = set()
        now = time.time()
        unique = []
        for c in out:
            key = _topic_key(c.get("topic") or c.get("question"))
            if not key or key in seen:
                continue
            seen.add(key)
            last = self._seen.get(key)
            if last and now - last < 3600:
                c = dict(c)
                c["priority"] = float(c.get("priority") or 1) - 6
            c["topic_key"] = key
            unique.append(c)
        unique.sort(key=lambda x: -float(x.get("priority") or 1))
        return unique

    def _self_seed_candidates(self, obs):
        """Generate autonomous study topics when no explicit goal/gap/queue exists."""
        seeds = []
        items = obs.get("knowledge_items") or []
        if isinstance(items, list):
            def _k(it):
                if not isinstance(it, dict):
                    return (9, 9e18)
                try:
                    conf = float(it.get("confidence") or 0.5)
                except Exception:
                    conf = 0.5
                try:
                    ts = int(it.get("updated_at") or it.get("created_at") or 0)
                except Exception:
                    ts = 0
                return (conf, ts)
            for it in sorted([x for x in items if isinstance(x, dict)], key=_k)[:8]:
                topic = _clip(it.get("topic") or it.get("title"), 200)
                if not topic:
                    continue
                conf = it.get("confidence")
                q = "ตรวจสอบความถูกต้อง เติมหลักฐาน และขยายความรู้ให้ลึกขึ้นเรื่อง: %s" % topic
                if isinstance(conf, (int, float)) and float(conf) < 0.7:
                    q = "หัวข้อนี้ยังความมั่นใจต่ำ (%s) ช่วยหาหลักฐานและสรุปใหม่: %s" % (conf, topic)
                seeds.append({"topic": topic, "question": q, "priority": 4, "kind": "self_review"})

        # 2.5) measurable scorecard gaps become self-generated improvement tasks
        for a in (obs.get("improvement_actions") or [])[:4]:
            if isinstance(a, dict):
                area=_clip(a.get("area"),40); action=_clip(a.get("action"),200); pr=float(a.get("priority") or 3)
            else:
                area,action,pr="gap",_clip(a,200),3
            if not action: continue
            seeds.append({"topic": f"[improve:{area}] {action}"[:200],
                          "question": f"วางแผนพัฒนาข้อบกพร่องนี้ให้ทำได้จริงและวัดผลได้: {action}. บอกขั้นตอน ข้อจำกัดจริง ตัวชี้วัดก่อน/หลัง",
                          "priority": 6+pr, "kind": "self_improvement_gap"})

        # 3) proactive web/online discovery (no human chat required)
        for t in self._discover_online_topics()[:4]:
            if isinstance(t, dict):
                topic = _clip(t.get("topic") or t.get("question"), 200)
                question = _clip(t.get("question") or topic, 1200)
            else:
                topic = _clip(t, 200)
                question = "ค้นข้อมูลล่าสุดจากแหล่งออนไลน์ที่น่าเชื่อถือ แล้วสรุปสิ่งสำคัญเรื่อง: " + topic
            if topic:
                seeds.append({"topic": topic, "question": question, "priority": 5,
                              "kind": "web_discovery", "topic_key": _topic_key(topic)})

        # 4) default curiosity seeds (safe, general, useful) so it never sits idle
        if not seeds:
            defaults = [
                "วิธีตรวจสอบข้อเท็จจริงก่อนบันทึกความรู้",
                "วิธีสรุปงานยาวให้ครบโดยไม่หลุดรายละเอียดสำคัญ",
                "วิธีวางแผนงานหลายหน้าตั้งแต่หน้าแรกถึงหน้าสุดท้าย",
                "วิธีประเมินความเสี่ยงและความปลอดภัยของคำสั่งผู้ใช้",
            ]
            for t in defaults:
                seeds.append({"topic": t,
                              "question": "ศึกษาหลักการที่ตรวจสอบได้และสรุปเป็นขั้นตอนสำหรับ Zyphere: " + t,
                              "priority": 3, "kind": "self_seed"})
        return seeds[:6]

    def _discover_online_topics(self):
        """Find fresh topics from public online sources (keyless) so Zyphere can learn by itself."""
        now = time.time()
        try:
            cache = self._discover_cache or {}
            if now - float(cache.get("t") or 0) < float(getattr(self, "_discover_every", 1800)) and cache.get("items"):
                return list(cache.get("items") or [])[:8]
        except Exception:
            pass
        topics = []
        seen = set()
        def add(topic, question=None, priority=5, kind="web_discovery"):
            t = _clip(topic, 200)
            k = _topic_key(t)
            if not t or len(t) < 6 or k in seen:
                return
            seen.add(k)
            topics.append({"topic": t, "question": _clip(question or ("วิเคราะห์เพื่อเรียนรู้และพัฒนาตนเองจากหัวข้อนี้: " + t), 1200),
                           "priority": priority, "kind": kind})

        # Wikipedia random + trending/current events (no key)
        try:
            import requests
            headers = {"User-Agent": "ZyphereAutonomous/1.0"}
            r = requests.get("https://en.wikipedia.org/api/rest_v1/page/random/summary", headers=headers, timeout=10)
            if r.ok:
                j = r.json() if r.content else {}
                title = _clip(j.get("title") or j.get("displaytitle"), 200)
                desc = _clip(j.get("description") or j.get("extract"), 240)
                if title:
                    add(title, f"เรียนรู้บริบทของ {title} จาก Wikipedia และสรุปสิ่งที่เปลี่ยนไปล่าสุด: {desc}", 5, "wikipedia_discovery")
            nowg = time.gmtime()
            url = "https://en.wikipedia.org/api/rest_v1/feed/featured/%04d/%02d/%02d" % (nowg.tm_year, nowg.tm_mon, nowg.tm_mday)
            r2 = requests.get(url, headers=headers, timeout=10)
            if r2.ok:
                j = r2.json() if r2.content else {}
                for item in (j.get("mostread", {}).get("articles") or [])[:6]:
                    title = _clip(item.get("title") or item.get("displaytitle"), 200)
                    desc = _clip(item.get("description") or item.get("extract"), 200)
                    if title:
                        add(title, f"หัวข้อกำลังได้รับความนิยมบน Wikipedia: {title}. สรุปประเด็นใหม่ที่ควรเรียนรู้: {desc}", 6, "wikipedia_trending")
                tfa = j.get("tfa") or {}
                if tfa.get("title"):
                    add(_clip(tfa.get("title"), 200), "บทความเด่นประจำวันของ Wikipedia: " + _clip(tfa.get("title"), 200), 5, "wikipedia_featured")
        except Exception:
            pass

        # Public RSS/Atom feeds (no API key) for fresher tech/world learning.
        try:
            import requests, xml.etree.ElementTree as ET
            headers = {"User-Agent": "ZyphereAutonomous/1.0"}
            feed_urls = [
                "https://news.google.com/rss/search?q=AI+technology+when:7d&hl=en-US&gl=US&ceid=US:en",
                "https://news.google.com/rss/search?q=%E0%B9%80%E0%B8%97%E0%B8%84%E0%B9%82%E0%B8%99%E0%B9%82%E0%B8%A5%E0%B8%A2%E0%B8%B5+AI+when:7d&hl=th&gl=TH&ceid=TH:th",
                "https://hnrss.org/frontpage",
            ]
            for fu in feed_urls:
                try:
                    rr = requests.get(fu, headers=headers, timeout=10)
                    if not rr.ok or not rr.content:
                        continue
                    root = ET.fromstring(rr.content)
                    # RSS items
                    items = root.findall('.//item')
                    # Atom fallback
                    if not items:
                        ns = {'a':'http://www.w3.org/2005/Atom'}
                        items = root.findall('.//a:entry', ns)
                    for it in items[:5]:
                        title = _clip((it.findtext('title') or (it.findtext('{http://www.w3.org/2005/Atom}title') if it is not None else '') or ''), 180)
                        link = _clip((it.findtext('link') or ''), 500)
                        if not link and it is not None:
                            lnode = it.find('{http://www.w3.org/2005/Atom}link')
                            if lnode is not None:
                                link = _clip(lnode.attrib.get('href') or '', 500)
                        pub = _clip((it.findtext('pubDate') or it.findtext('{http://www.w3.org/2005/Atom}updated') or ''), 80)
                        if title:
                            q = f"ข่าว/อัปเดตล่าสุด: {title}. สรุปข้อเท็จจริง ผลกระทบ และสิ่งที่ Zyphere ควรเรียนรู้พร้อมแหล่งอ้างอิง"
                            add(title, q, 8, "rss_discovery")
                            # attach evidence hint in topic text for downstream prompt
                            if link:
                                topics[-1]["evidence_url"] = link
                            if pub:
                                topics[-1]["published"] = pub
                except Exception:
                    continue
        except Exception:
            pass

        # lightweight web search discovery via existing hub (duckduckgo/open sources) if available
        try:
            if self.knowledge and hasattr(self.knowledge, "search_all"):
                for probe_q in ["latest important AI technology science world event 2026", "AI safety law latest updates", "Thailand technology news today", "new software engineering tools 2026"]:
                    probe = self.knowledge.search_all(probe_q, n=3, sources=["web", "wikipedia"])
                    for item in ((probe or {}).get("results") or [])[:4]:
                        title = _clip(item.get("title") or item.get("text"), 180)
                        url = _clip(item.get("url") or "", 500)
                        if title:
                            add(title, "ตรวจสอบแนวโน้มเทคโนโลยี/วิชาการจากแหล่งสาธารณะ (พร้อมลิงก์หลักฐาน): " + title, 6, "web_discovery")
                            if url:
                                topics[-1]["evidence_url"] = url
        except Exception:
            pass
        # dedupe/rank and keep top-N
        out = sorted(topics, key=lambda x: (-float(x.get("priority") or 0), 0 if x.get("kind")=="rss_discovery" else 1))[:10]
        try:
            self._discover_cache = {"t": time.time(), "items": out}
        except Exception:
            pass
        return out

    # -------------------------------------------------------------- helpers
    @staticmethod
    def _confidence_value(res):
        c = res.get("confidence")
        if isinstance(c, dict):
            try:
                return float(c.get("score") or 0)
            except Exception:
                return 0.0
        if isinstance(c, (int, float)):
            return float(c)
        v = ((res.get("verification") or {}).get("confidence") or {}).get("score")
        try:
            return float(v or 0)
        except Exception:
            return 0.0

    def _safe(self, text):
        low = str(text or "").lower()
        if any(b in low for b in _BLOCK):
            return False
        if self.safety:
            try:
                dec = self.safety.evaluate(text, "autonomous_thinking")
                if isinstance(dec, dict) and str(dec.get("decision") or "").upper() == "BLOCK":
                    return False
            except Exception:
                pass
        return True

    def _summarise(self, cycles):
        return {
            "ok": True,
            "thoughts": len(cycles),
            "accepted": sum(1 for x in cycles if x.get("reflection", {}).get("accepted")),
            "learned": sum(len(x.get("learned") or []) for x in cycles),
            "topics": [_clip(x.get("topic"), 120) for x in cycles][:5],
            "t": int(time.time()),
        }

    # ---------------------------------------------------------------- cycle
    def cycle(self, focus=None, max_questions=None, use_llm=None, sources=None, learn=None):
        """Run one self-thinking cycle. Safe to call manually at any time."""
        started = time.time()
        obs = self._observe()

        dept = None
        if focus:
            if isinstance(focus, dict):
                topic = _clip(focus.get("topic") or focus.get("title") or focus.get("question"), 200)
                question = _clip(focus.get("question") or focus.get("text") or topic, 1200)
                kind = _clip(focus.get("kind") or "manual", 40)
                dept = _clip(focus.get("department") or focus.get("dept"), 40) or None
            else:
                topic = _clip(focus, 200)
                question, kind = topic, "manual"
            selected = [{"topic": topic, "question": question, "kind": kind,
                         "priority": 99, "topic_key": _topic_key(topic), "department": dept}]
        else:
            # Department round-robin focus (separates learning responsibility by domain).
            if self._departments:
                dept = self._departments[self._dept_index % len(self._departments)]
                self._dept_index = (self._dept_index + 1) % len(self._departments)
            templates = {
                "news": "ข่าว/เหตุการณ์ล่าสุดเกี่ยวกับ {t} มีอะไรสำคัญ และ Zyphere ควรเรียนรู้อะไร",
                "technology": "เทคโนโลยี/AI ที่เกี่ยวกับ {t} มีแนวโน้มอะไรที่ Zyphere ควรนำไปพัฒนาตัวเอง",
                "law": "กฎหมาย/ข้อกำกับที่เกี่ยวข้องกับ {t} มีข้อควรระวังอะไร (อธิบายแบบเป็นกลาง)",
                "safety": "ความเสี่ยงด้านความปลอดภัย/ความน่าเชื่อถือของ {t} และวิธีที่ Zyphere ควรป้องกัน",
                "writing": "แนวทางเขียน/อธิบายเรื่อง {t} ให้ชัด ถูกต้อง และตรวจสอบได้",
                "system_quality": "วิธีทำให้ Zyphere ทำงานเรื่อง {t} ได้ดีขึ้น/เสถียรขึ้น และวัดผลอย่างไร",
                "knowledge": "สรุปความรู้สำคัญเรื่อง {t} แบบมีหลักฐาน พร้อมสิ่งที่ต้องตรวจสอบเพิ่ม",
                "product": "โอกาสพัฒนาผลิตภัณฑ์ Zyphere จากเรื่อง {t} ที่ผู้ใช้ได้ประโยชน์จริง",
            }
            selected = self._candidates(obs)
            if dept:
                base_topic = _clip((selected[0].get("topic") if selected else "Zyphere autonomous learning"), 160)
                q = templates.get(dept, "วิเคราะห์หัวข้อ {t} ให้มีหลักฐานและขั้นตอนชัดเจน").format(t=base_topic)
                selected.insert(0, {"topic": f"[{dept}] {base_topic}", "question": _clip(q, 1200), "kind": "department", "priority": 10, "topic_key": _topic_key(dept+":"+base_topic), "department": dept})
        n = max(1, int(max_questions or self.max_questions))
        selected = selected[:n]
        thoughts = []
        learned_all = []
        use_llm = self.use_llm if use_llm is None else bool(use_llm)
        sources = list(sources or self.sources)
        do_learn = self.learn_enabled if learn is None else bool(learn)

        if not selected:
            result = {"ok": True, "thoughts": [], "learned": [], "department": dept,
                      "note": "no candidate topic right now; queued topics or next discovery cycle will be used"}
            with self._lock:
                self.last_cycle = self._summarise([])
            return result
        if not self.multi_agent:
            return {"ok": False, "error": "multi-agent unavailable"}

        for c in selected:
            topic = _clip(c.get("topic"), 200)
            question = _clip(c.get("question") or topic, 1200)
            item = {"topic": topic, "question": question, "kind": c.get("kind") or "auto"}
            if not question or not self._safe(question):
                item.update({"ok": False, "error": "blocked or empty question"})
                thoughts.append(item)
                continue

            context = dict(obs)
            context["self_trigger"] = {"kind": item["kind"], "t": int(time.time())}
            res = self.multi_agent.solve(question, context=context, use_llm=use_llm,
                                         rounds=1, sources=sources)
            if not res.get("ok"):
                item.update({"ok": False, "error": res.get("error") or "solve failed"})
                thoughts.append(item)
                continue

            answer = _clip(res.get("answer") or (res.get("final") or {}).get("answer"), 2400)
            critique = {"score": 70, "verdict": "unavailable", "issues": []}
            if self.reasoning and hasattr(self.reasoning, "critique"):
                try:
                    got = self.reasoning.critique(answer, res.get("evidence"), question)
                    if got and got.get("ok"):
                        critique = got
                except Exception:
                    pass

            conf = self._confidence_value(res)
            checks = list(((res.get("verification") or {}).get("missing_checks") or [])[:5])
            accepted = (float(critique.get("score") or 0) >= self.critique_min and
                        conf >= self.confidence_min)
            item.update({
                "ok": True,
                "answer": answer,
                "confidence": conf,
                "critique_score": float(critique.get("score") or 0),
                "critique": critique,
                "evidence_count": len(res.get("evidence") or []),
                "open_questions": checks,
                "reflection": {
                    "accepted": accepted,
                    "reason": ("accepted: confidence/critique passed" if accepted else "not accepted: needs stronger evidence or revision"),
                    "next_checks": checks,
                    "must_fix": list((res.get("critique") or {}).get("must_fix") or []),
                },
                "trace_steps": len(res.get("trace") or []),
                "department": dept or c.get("department"),
            })

            if accepted and not checks:
                item["reflection"]["next_checks"] = ["ติดตามข้อมูลใหม่เพื่อยืนยันซ้ำในรอบถัดไป"]

            if accepted and do_learn and callable(self.learn_fn):
                evidence = []
                for e in (res.get("evidence") or [])[:8]:
                    if isinstance(e, dict):
                        evidence.append({k: _clip(e.get(k), 300) for k in ("title", "url", "source", "snippet") if e.get(k)})
                note = {
                    "topic": topic,
                    "question": question,
                    "summary": answer,
                    "source": "autonomous_thinking",
                    "confidence": conf,
                    "critique_score": critique.get("score"),
                    "evidence": evidence,
                    "next_steps": checks or ["ทบทวนซ้ำและหาหลักฐานเพิ่มเมื่อมีข้อมูลใหม่"],
                    "department": dept or c.get("department"),
                }
                try:
                    saved = self.learn_fn(note) or {}
                    item["learned"] = {"ok": True, "saved": saved}
                    learned_all.append(topic)
                except Exception as e:
                    item["learned"] = {"ok": False, "error": _clip(e, 200)}
            else:
                item["learned"] = {"ok": False, "skipped": (not accepted and "not_accepted") or (not do_learn and "learn_disabled") or "no_learn_fn"}

            # When not accepted, auto-improve: capture lesson + trigger in-house improvement loop.
            if (not accepted) and callable(getattr(self, "improve_fn", None)):
                try:
                    imp = self.improve_fn({
                        "topic": topic, "question": question, "answer": answer,
                        "critique": critique, "evidence_count": len(res.get("evidence") or []),
                        "checks": checks, "department": dept or c.get("department"),
                        "confidence": conf,
                    }) or {}
                    item["self_improve"] = imp
                except Exception as e:
                    item["self_improve"] = {"ok": False, "error": _clip(e, 200)}

            thoughts.append(item)

        summary = self._summarise(thoughts)
        summary.update({
            "elapsed_ms": int((time.time() - started) * 1000),
            "observations": list((obs or {}).keys())[:12],
            "thoughts_detail": thoughts,
            "learned": learned_all,
            "use_llm": use_llm,
            "sources": sources,
            "department": dept,
            "departments": list(self._departments),
        })
        # per-department learning stats (verifiable)
        if dept:
            st = self._dept_stats.setdefault(dept, {"runs": 0, "learned": 0, "last_confidence": None, "last_topic": None, "last_at": None})
            st["runs"] = int(st.get("runs") or 0) + 1
            st["learned"] = int(st.get("learned") or 0) + len(learned_all)
            confs = [float(t.get("confidence") or 0) for t in thoughts if isinstance(t, dict) and t.get("ok")]
            st["last_confidence"] = round(sum(confs)/len(confs), 3) if confs else st.get("last_confidence")
            st["last_topic"] = (thoughts[0].get("topic") if thoughts else None) or st.get("last_topic")
            st["last_at"] = int(time.time())
            st["last_accepted"] = int(summary.get("accepted") or 0)
            summary["department_stats"] = dict(st)
        # self-eval after cycle (verifiable, lightweight) -> feed back into next policy
        eval_out = {
            "ok": True,
            "t": int(time.time()),
            "department": dept,
            "thoughts": len(thoughts),
            "accepted": int(summary.get("accepted") or 0),
            "learned": len(learned_all),
            "avg_confidence": round(sum(float(t.get("confidence") or 0) for t in thoughts if isinstance(t, dict) and t.get("ok")) / max(1, len([t for t in thoughts if isinstance(t, dict) and t.get("ok")])), 3),
        }
        # adaptive pace + bounded policy nudge
        accepted = int(summary.get("accepted") or 0)
        learned_n = len(learned_all)
        if accepted > 0 or learned_n > 0:
            next_interval = self._min_interval
            # productive: allow slightly more questions next cycles (bounded)
            self.max_questions = min(10, max(self.max_questions, min(5, self.max_questions + 1)))
            eval_out["policy"] = "productive_speed_up"
        elif len(thoughts) == 0:
            next_interval = min(self._max_interval, max(self.interval, self._min_interval * 2))
            eval_out["policy"] = "idle_slow_down"
        else:
            next_interval = min(self._max_interval, max(self.interval, int(self.interval * 1.5)))
            # not productive: be a bit stricter and narrower to improve quality
            self.max_questions = max(1, min(self.max_questions, 3))
            eval_out["policy"] = "low_yield_tighten"
        summary["next_interval_sec"] = int(next_interval)
        summary["self_eval"] = eval_out
        self.last_eval = eval_out
        with self._lock:
            self.last_cycle = summary
            self._history.append({"t": summary["t"], "thoughts": summary["thoughts"],
                                  "accepted": summary["accepted"], "learned": summary["learned"],
                                  "topics": summary["topics"], "department": dept})
        return summary

    # --------------------------------------------------------------- runner
    def run(self, max_cycles=None, interval=None, initial_delay=None, stop=None):
        """Background loop. Use stop Event to break early."""
        with self._lock:
            self.running = True
        limit = self.max_cycles if max_cycles is None else int(max_cycles or 0)
        base_interval = max(self._min_interval, int(interval or self.interval))
        delay = self.initial_delay if initial_delay is None else max(0, int(initial_delay or 0))
        if delay and self._stop.wait(delay):
            with self._lock:
                self.running = False
            return {"ok": True, "stopped": True, "cycles_run": 0}

        ran = 0
        while True:
            event = stop or self._stop
            if event.is_set():
                break
            if limit > 0 and ran >= limit:
                break
            try:
                res = self.cycle()
            except Exception as e:
                res = {"ok": False, "error": _clip(e, 200), "t": int(time.time())}
                with self._lock:
                    self.last_cycle = res
            ran += 1
            with self._lock:
                self.cycles += 1
            # Adaptive interval (bounded) so system speeds up when learning is productive.
            wait_sec = base_interval
            try:
                ni = int((res or {}).get("next_interval_sec") or 0)
                if ni > 0:
                    wait_sec = max(self._min_interval, min(self._max_interval, ni))
            except Exception:
                wait_sec = base_interval
            if event.wait(wait_sec):
                break
        with self._lock:
            self.running = False
        return {"ok": True, "stopped": event.is_set(), "cycles_run": ran}

    def start(self):
        """Start the self-thinking daemon. Manual cycle() works even if disabled."""
        if not self.enabled:
            return {"ok": False, "error": "AUTONOMOUS_THINKING=0 — ระบบถูกปิด"}
        with self._lock:
            if self._thread and self._thread.is_alive():
                return {"ok": True, "already_running": True, "status": self.status()}
            self._stop.clear()
            self._thread = threading.Thread(target=self.run, daemon=True,
                                            name="zyphere-autonomous-thinking")
            self._thread.start()
        return {"ok": True, "started": True, "status": self.status()}

    def stop(self):
        self._stop.set()
        with self._lock:
            thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=2)
        return {"ok": True, "stopped": True, "status": self.status()}
