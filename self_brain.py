"""Zyphere Self-Brain - experience memory, skill distillation, self-eval history,
and local agent-to-agent mailbox.

This does NOT train or copy external model weights. It stores verifiable lessons
from Zyphere's own work (autonomous cycles, tasks, evals, user feedback) and
feeds them back into future decisions. It is designed to work offline-first.
"""
from __future__ import annotations
import json, os, time, threading, re, hashlib
from collections import deque


def _now():
    return int(time.time())


def _clip(v, n=800):
    s = re.sub(r"\s+", " ", str(v or "")).strip()
    return s[:n]


def _safe_id(prefix="mem"):
    return f"{prefix}_{_now()}_{hashlib.sha1(os.urandom(8)).hexdigest()[:8]}"


class SelfBrain:
    def __init__(self, base_dir, brain=None, safety=None):
        self.base_dir = base_dir
        self.data_dir = os.path.join(base_dir, "data", "self_brain")
        os.makedirs(self.data_dir, exist_ok=True)
        self.exp_path = os.path.join(self.data_dir, "experiences.json")
        self.skills_path = os.path.join(self.data_dir, "skills.json")
        self.eval_path = os.path.join(self.data_dir, "eval_history.json")
        self.inbox_path = os.path.join(self.data_dir, "agent_inbox.json")
        self.outbox_path = os.path.join(self.data_dir, "agent_outbox.json")
        self.brain = brain
        self.safety = safety
        self.lock = threading.RLock()
        self.experiences = []
        self.skills = []
        self.eval_history = []
        self.agent_inbox = []
        self.agent_outbox = []
        self._load()

    # ---------------- persistence ----------------
    def _read(self, path, default):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default

    def _write(self, path, data):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)

    def _load(self):
        with self.lock:
            self.experiences = self._read(self.exp_path, [])
            self.skills = self._read(self.skills_path, [])
            self.eval_history = self._read(self.eval_path, [])
            self.agent_inbox = self._read(self.inbox_path, [])
            self.agent_outbox = self._read(self.outbox_path, [])
            if not isinstance(self.experiences, list): self.experiences = []
            if not isinstance(self.skills, list): self.skills = []
            if not isinstance(self.eval_history, list): self.eval_history = []
            if not isinstance(self.agent_inbox, list): self.agent_inbox = []
            if not isinstance(self.agent_outbox, list): self.agent_outbox = []

    def _save_all(self):
        with self.lock:
            self._write(self.exp_path, self.experiences[-1000:])
            self._write(self.skills_path, self.skills[-500:])
            self._write(self.eval_path, self.eval_history[-500:])
            self._write(self.inbox_path, self.agent_inbox[-500:])
            self._write(self.outbox_path, self.agent_outbox[-500:])

    # ---------------- safety ----------------
    def _blocked(self, text, context):
        if not self.safety:
            return None
        try:
            dec = self.safety.evaluate(str(text or ""), context)
            if dec.get("decision") == "BLOCK":
                return dec
        except Exception:
            return None
        return None

    # ---------------- experiences ----------------
    def remember_experience(self, kind, title, lesson, outcome="unknown", source="self", evidence=None, confidence=0.6, meta=None):
        text = f"{title}\n{lesson}"
        dec = self._blocked(text, "self_brain")
        if dec:
            return {"ok": False, "error": "blocked_by_safety", "safety": dec.get("message")}
        item = {
            "id": _safe_id("exp"),
            "t": _now(),
            "kind": _clip(kind, 60) or "lesson",
            "title": _clip(title, 200),
            "lesson": _clip(lesson, 2000),
            "outcome": _clip(outcome, 60),
            "source": _clip(source, 80),
            "confidence": max(0.0, min(1.0, float(confidence or 0))),
            "evidence": [ _clip(e, 300) for e in (evidence or []) if str(e).strip() ][:8],
            "meta": meta if isinstance(meta, dict) else {},
        }
        with self.lock:
            # dedupe by title+lesson hash
            h = hashlib.sha1((item["title"]+"|"+item["lesson"]).encode("utf-8","ignore")).hexdigest()
            for ex in self.experiences[-200:]:
                if ex.get("_h") == h:
                    ex["t"] = item["t"]
                    ex["confidence"] = max(float(ex.get("confidence") or 0), item["confidence"])
                    self._save_all()
                    return {"ok": True, "updated": True, "id": ex.get("id")}
            item["_h"] = h
            self.experiences.append(item)
            # also distill into local symbolic brain if available
            try:
                if self.brain and hasattr(self.brain, "learn_text"):
                    self.brain.learn_text(item["title"] + " : " + item["lesson"], source="self_brain")
            except Exception:
                pass
            self._save_all()
        return {"ok": True, "id": item["id"]}

    def search_experiences(self, query, limit=6):
        q = _clip(query, 300).lower()
        terms = [t for t in re.findall(r"[\wก-๙]{2,}", q) if t]
        scored = []
        with self.lock:
            items = list(self.experiences)
        for it in items:
            hay = ((it.get("title") or "") + " " + (it.get("lesson") or "") + " " + (it.get("kind") or "")).lower()
            score = 0
            for t in terms:
                if t in hay:
                    score += 2
            # recency/confidence small boost
            score += float(it.get("confidence") or 0)
            score += min(1.0, max(0.0, (int(it.get("t") or 0) - (_now()-30*86400)) / (30*86400))) * 0.5
            if score > 0:
                scored.append((score, it))
        scored.sort(key=lambda x: x[0], reverse=True)
        out = []
        for _, it in scored[:max(1, min(int(limit or 6), 20))]:
            o = dict(it); o.pop("_h", None); out.append(o)
        return {"ok": True, "items": out, "total": len(out)}

    def context_for_prompt(self, query, limit=5):
        res = self.search_experiences(query, limit=limit)
        items = res.get("items") or []
        if not items:
            return ""
        lines = ["บทเรียนจากประสบการณ์ของ Zyphere (ใช้เป็นบริบท ไม่ใช่ข้อเท็จจริงจากผู้ใช้):"]
        for it in items:
            lines.append(f"- [{it.get('kind')}] {it.get('title')}: {it.get('lesson')} (ผล:{it.get('outcome')}, conf:{it.get('confidence')})")
        return "\n".join(lines)

    # ---------------- skills ----------------
    def upsert_skill(self, name, procedure, checks=None, source="self", confidence=0.7):
        name = _clip(name, 120)
        procedure = _clip(procedure, 3000)
        if not name or not procedure:
            return {"ok": False, "error": "missing name/procedure"}
        dec = self._blocked(name + "\n" + procedure, "self_brain_skill")
        if dec:
            return {"ok": False, "error": "blocked_by_safety"}
        item = {
            "id": _safe_id("skill"),
            "t": _now(),
            "name": name,
            "procedure": procedure,
            "checks": [ _clip(c,200) for c in (checks or []) if str(c).strip() ][:12],
            "source": _clip(source,80),
            "confidence": max(0.0, min(1.0, float(confidence or 0))),
            "uses": 0,
            "successes": 0,
        }
        with self.lock:
            for sk in self.skills:
                if (sk.get("name") or "").lower() == name.lower():
                    sk.update({k:v for k,v in item.items() if k not in ("id","uses","successes")})
                    sk["t"] = _now()
                    self._save_all()
                    return {"ok": True, "updated": True, "id": sk.get("id")}
            self.skills.append(item)
            self._save_all()
        return {"ok": True, "id": item["id"]}

    def record_skill_use(self, name, success=True):
        with self.lock:
            for sk in self.skills:
                if (sk.get("name") or "").lower() == str(name or "").lower():
                    sk["uses"] = int(sk.get("uses") or 0) + 1
                    if success: sk["successes"] = int(sk.get("successes") or 0) + 1
                    sk["t"] = _now()
                    self._save_all()
                    return {"ok": True, "skill": sk}
        return {"ok": False, "error": "not found"}

    # ---------------- self eval history ----------------
    def record_eval(self, result):
        if not isinstance(result, dict):
            return {"ok": False, "error": "invalid result"}
        item = {
            "t": _now(),
            "capability_score": result.get("capability_score"),
            "max_score": result.get("max_score"),
            "percent": result.get("percent"),
            "passed": result.get("passed"),
            "total": result.get("total"),
            "mode": result.get("mode"),
        }
        with self.lock:
            self.eval_history.append(item)
            self._save_all()
            prev = self.eval_history[-2] if len(self.eval_history) >= 2 else None
            delta = None
            if prev and isinstance(prev.get("capability_score"), (int,float)) and isinstance(item.get("capability_score"), (int,float)):
                delta = float(item["capability_score"]) - float(prev["capability_score"])
        # store as experience too
        self.remember_experience(
            kind="self_eval",
            title="Self evaluation result",
            lesson=f"score={item.get('capability_score')}/{item.get('max_score')} passed={item.get('passed')}/{item.get('total')}",
            outcome="pass" if item.get("passed")==item.get("total") else "mixed",
            source="eval_harness",
            confidence=1.0,
            meta={"delta": delta}
        )
        return {"ok": True, "item": item, "delta": delta}

    # ---------------- agent-to-agent mailbox (local, auditable) ----------------
    def post_agent_message(self, from_agent, to_agent, message, channel="local", meta=None):
        text = str(message or "")
        dec = self._blocked(text, "agent_message")
        if dec:
            return {"ok": False, "error": "blocked_by_safety"}
        item = {
            "id": _safe_id("msg"),
            "t": _now(),
            "from": _clip(from_agent, 80) or "zyphere",
            "to": _clip(to_agent, 80) or "agent",
            "channel": _clip(channel, 40),
            "message": _clip(text, 4000),
            "meta": meta if isinstance(meta, dict) else {},
            "status": "queued"
        }
        with self.lock:
            self.agent_outbox.append(item)
            # local loopback inbox for visibility
            self.agent_inbox.append(dict(item, status="received_local"))
            self._save_all()
        return {"ok": True, "message": {k:v for k,v in item.items() if k != "message"}, "id": item["id"]}

    def list_agent_messages(self, box="inbox", limit=50):
        with self.lock:
            items = list(self.agent_inbox if box == "inbox" else self.agent_outbox)
        items = items[-max(1,min(int(limit or 50),200)):]
        # do not leak huge content by default
        out = []
        for it in reversed(items):
            o = dict(it)
            o["message_preview"] = _clip(o.pop("message", ""), 240)
            out.append(o)
        return {"ok": True, "box": box, "items": out, "count": len(out)}

    # ---------------- status ----------------
    def status(self):
        with self.lock:
            last_eval = self.eval_history[-1] if self.eval_history else None
            return {
                "ok": True,
                "experiences": len(self.experiences),
                "skills": len(self.skills),
                "eval_history": len(self.eval_history),
                "agent_inbox": len(self.agent_inbox),
                "agent_outbox": len(self.agent_outbox),
                "last_eval": last_eval,
                "principles": [
                    "learn from verified experience",
                    "no secrets stored",
                    "safety gate before actions",
                    "honest metrics only",
                ],
            }
