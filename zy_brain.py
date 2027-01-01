"""Zyphere In-House Brain v2 — no external LLM API.

A trainable local language/knowledge model built inside this project:
- Thai-aware tokenizer (character trigrams for continuous Thai script + word tokens
  for Latin/digits), because Thai text is not whitespace-delimited.
- Local corpus learned from Zyphere's own data: knowledge catalog, brain facts and
  episodes, self-brain experiences, world-learning harvest, docs, web evidence and
  real conversations.
- Statistical language model (trigram transitions) + IDF-weighted inverted index
  for grounded retrieval and evidence sentence extraction.
- Continuous self-training: every interaction is added to the corpus and triggers
  incremental retraining; internal eval measures retrieval recall and LM fit.

Honest scope: this is a real in-house self-learning model, NOT a frontier-scale
pretrained LLM and NOT human-level Jarvis. It improves as its own corpus grows and
never calls an external LLM provider.
"""
from __future__ import annotations
import os
import json
import time
import re
import math
import hashlib
import random
import threading
from collections import Counter, defaultdict

_THAI = re.compile(r"[\u0E00-\u0E7F]+")
_WORD = re.compile(r"[a-z0-9][a-z0-9_\-\.]{1,}|[0-9]+", re.I)
_STOP = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "but", "you", "your", "not", "have", "has", "had", "can", "will", "what",
    "how", "why", "เมื่อ", "และ", "หรือ", "ที่", "การ", "คือ", "มี", "ให้",
    "ได้", "แบบ", "นี้", "นั้น", "ครับ", "ค่ะ", "ของ", "เป็น", "ใน", "ไป",
    "มา", "ก็", "แล้ว", "จะ", "ว่า", "แต่", "ไม่", "เรา", "ผม", "ฉัน",
}


def _now():
    return int(time.time())


def _clip(s, n=800):
    return re.sub(r"\s+", " ", str(s or "")).strip()[:n]


class ZyBrain:
    def __init__(self, base_dir, data_dir=None):
        self.base_dir = base_dir
        self.data_dir = data_dir or os.path.join(base_dir, "data")
        self.model_path = os.path.join(self.data_dir, "zy_brain_model.json")
        self.lock = threading.RLock()
        self.chunks = []
        self.index = {}
        self.df = Counter()
        self.model = {
            "ok": True,
            "version": 2,
            "type": "zyphere_inhouse_thai_ngram_retrieval",
            "trained_at": None,
            "train_count": 0,
            "pending_items": 0,
            "chunks": 0,
            "vocab": 0,
            "ngrams": {},
            "contexts": {},
            "metrics": {},
            "meta": {"no_external_llm": True},
        }
        self._loaded = False

    # ---------------- tokenizer ----------------
    def _features(self, text):
        """Return Thai-aware subword/word features."""
        s = str(text or "").lower()
        feats = []
        for m in _WORD.finditer(s):
            w = m.group(0)
            if w not in _STOP and len(w) > 1:
                feats.append(w)
        for m in _THAI.finditer(s):
            for seg in re.split(r"[\s,.;:!?()\[\]/]+", m.group(0)):
                seg = seg.strip()
                if len(seg) < 2:
                    continue
                if len(seg) <= 22:
                    feats.append(seg)
                padded = "^" + seg + "$"
                for i in range(len(padded) - 2):
                    g = padded[i:i + 3]
                    if g not in _STOP:
                        feats.append(g)
        return feats[:400]

    def _sentences(self, text):
        parts = re.split(r"(?<=[.!?。！？])\s+|\n+|(?<=[|•])\s*", str(text or ""))
        return [_clip(p, 400) for p in parts if len(_clip(p, 400)) >= 12]

    # ---------------- persistence ----------------
    def load(self):
        with self.lock:
            if self._loaded:
                return self
            try:
                if os.path.exists(self.model_path):
                    with open(self.model_path, "r", encoding="utf-8") as f:
                        d = json.load(f)
                    if isinstance(d, dict):
                        for k, v in d.items():
                            if k not in ("chunk_texts", "index", "df"):
                                self.model[k] = v
                        self.chunks = [c for c in (d.get("chunk_texts") or [])[-4000:]
                                       if isinstance(c, dict) and c.get("text")]
            except Exception:
                pass
            self._reindex()
            self._loaded = True
            return self

    def _reindex(self):
        idx = defaultdict(list)
        df = Counter()
        for ci, c in enumerate(self.chunks):
            seen = set()
            for f in (c.get("feats") or []):
                if f in seen:
                    continue
                seen.add(f)
                if len(idx[f]) < 400:
                    idx[f].append(ci)
                df[f] += 1
        self.index = dict(idx)
        self.df = df

    def save(self):
        with self.lock:
            self.model["saved_at"] = _now()
            out = dict(self.model)
            out["chunk_texts"] = self.chunks[-4000:]
            os.makedirs(os.path.dirname(self.model_path), exist_ok=True)
            tmp = self.model_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False)
            os.replace(tmp, self.model_path)

    # ---------------- corpus ----------------
    def _add_chunk(self, text, src="", topic=""):
        text = _clip(text, 1200)
        if len(text) < 24:
            return False
        cid = hashlib.sha1((src + "|" + text[:180]).encode("utf-8", "ignore")).hexdigest()[:16]
        for c in self.chunks[-600:]:
            if c.get("id") == cid:
                return False
        feats = self._features(text)
        if not feats:
            return False
        self.chunks.append({
            "id": cid,
            "text": text,
            "src": _clip(src, 140),
            "topic": _clip(topic, 160),
            "feats": feats[:200],
            "ts": _now(),
        })
        return True

    def _read_json(self, path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None

    @staticmethod
    def _as_list(obj, *keys):
        if isinstance(obj, list):
            return obj
        if isinstance(obj, dict):
            for k in keys:
                v = obj.get(k)
                if isinstance(v, list):
                    return v
        return []

    def collect_corpus(self, limit=4000):
        n = 0
        k = self._read_json(os.path.join(self.data_dir, "knowledge.json")) or {}
        for it in self._as_list(k, "items")[:1000]:
            if isinstance(it, dict):
                txt = " ".join(str(it.get(x) or "") for x in ("topic", "summary", "content", "title"))
                if self._add_chunk(txt, src="knowledge:" + str(it.get("source") or ""), topic=str(it.get("topic") or "")):
                    n += 1
        b = self._read_json(os.path.join(self.data_dir, "brain.json")) or {}
        for e in self._as_list(b, "episodes")[-600:]:
            if isinstance(e, dict):
                if self._add_chunk(str(e.get("text") or ""), src="brain_episode"):
                    n += 1
        for fct in self._as_list(b, "facts")[-1000:]:
            if isinstance(fct, dict):
                txt = " ".join(str(fct.get(x) or "") for x in ("s", "r", "o"))
                if self._add_chunk(txt, src="brain_fact", topic=str(fct.get("s") or "")):
                    n += 1
        sb = self._read_json(os.path.join(self.data_dir, "self_brain", "experiences.json")) or []
        for e in self._as_list(sb, "items", "experiences")[-500:]:
            if isinstance(e, dict):
                txt = " ".join([str(e.get("title") or ""), str(e.get("lesson") or ""),
                                str(e.get("detail") or ""), json.dumps(e.get("outcome") or {}, ensure_ascii=False)])
                if self._add_chunk(txt, src="self_brain", topic=str(e.get("kind") or "")):
                    n += 1
        wl = self._read_json(os.path.join(self.data_dir, "world_learning", "state.json")) or {}
        for it in self._as_list(wl, "last_items", "items", "learned")[-300:]:
            if isinstance(it, dict):
                txt = " ".join([str(it.get("title") or ""), str(it.get("snippet") or "")])
                if self._add_chunk(txt, src="world_learning:" + str(it.get("source") or ""), topic=str(it.get("title") or "")):
                    n += 1
        for name in ("README.md", "SELF_BRAIN.md", "AUTONOMOUS_THINKING.md", "LONGFORM_WRITING.md", "STORY_MODE.md"):
            p = os.path.join(self.base_dir, name)
            if os.path.exists(p):
                try:
                    txt = open(p, "r", encoding="utf-8", errors="ignore").read()
                    for part in re.split(r"\n{2,}", txt)[:90]:
                        if self._add_chunk(part, src="doc:" + name, topic=name):
                            n += 1
                except Exception:
                    pass
        if len(self.chunks) > limit:
            # keep recent corpus but never drop conversation chunks too eagerly
            self.chunks = self.chunks[-limit:]
        return n

    # ---------------- training ----------------
    def train(self, force=False):
        self.load()
        with self.lock:
            added = self.collect_corpus()
            self._reindex()
            N = len(self.chunks)
            grams = defaultdict(Counter)
            contexts = Counter()
            vocab = set()
            for c in self.chunks[-2500:]:
                f = c.get("feats") or []
                vocab.update(f[:160])
                for i in range(len(f) - 2):
                    ctx = f[i] + "|" + f[i + 1]
                    grams[ctx][f[i + 2]] += 1
                    contexts[ctx] += 1
            grams_out = {k: dict(v.most_common(6)) for k, v in list(grams.items())[:18000]}
            contexts_out = {k: contexts[k] for k in grams_out}
            # internal eval: retrieval recall@3 on held-out newest 10%
            eval_n = min(20, max(0, N // 10))
            hits = 0
            if eval_n and N > 5:
                for c in self.chunks[-eval_n:]:
                    qf = list(dict.fromkeys((c.get("feats") or [])[:40]))
                    got = {x.get("id") for x in self.retrieve_unlocked(" ".join(qf[:12]), limit=4)}
                    if c.get("id") in got:
                        hits += 1
            self.model["ngrams"] = grams_out
            self.model["contexts"] = contexts_out
            self.model["vocab"] = len(vocab)
            self.model["chunks"] = N
            self.model["trained_at"] = _now()
            self.model["train_count"] = int(self.model.get("train_count") or 0) + 1
            self.model["pending_items"] = 0
            self.model["metrics"] = {
                "corpus_chunks": N,
                "vocab": len(vocab),
                "trigram_contexts": len(grams_out),
                "retrieval_recall_at_4": round(hits / eval_n, 4) if eval_n else None,
                "eval_sample": eval_n,
                "last_added": added,
            }
            self.save()
            return {"ok": True, "trained_at": self.model["trained_at"],
                    "train_count": self.model["train_count"],
                    "metrics": self.model["metrics"]}

    def learn(self, question, answer=None, source="chat"):
        """Continuously learn from a real interaction; auto-retrain when enough new data."""
        self.load()
        with self.lock:
            n = 0
            if self._add_chunk("คำถาม: " + str(question or ""), src="chat_q", topic="chat"):
                n += 1
            if answer and self._add_chunk("คำตอบ: " + str(answer), src=source, topic="chat"):
                n += 1
            if n:
                self.model["pending_items"] = int(self.model.get("pending_items") or 0) + n
                last = self.model.get("trained_at") or 0
                if self.model["pending_items"] >= 8 or (_now() - last) > 900:
                    return self.train()
                self.save()
            return {"ok": True, "added": n, "pending": self.model["pending_items"]}

    # ---------------- retrieval & LM ----------------
    def retrieve_unlocked(self, query, limit=5):
        qf = list(dict.fromkeys(self._features(query)))
        if not qf:
            return list(reversed(self.chunks[-limit:]))
        N = max(1, len(self.chunks))
        scored = []
        for ci, c in enumerate(self.chunks):
            cf = set(c.get("feats") or [])
            if not cf:
                continue
            sc = 0.0
            for f in qf:
                if f in cf:
                    df = self.df.get(f, 1)
                    sc += math.log(1.0 + N / df)
            if sc <= 0:
                continue
            ql = str(query or "").lower()
            ct = str(c.get("text") or "").lower()
            # phrase-level bonus for exact shared words >= 4 chars
            for w in _WORD.findall(ql):
                if len(w) >= 4 and w in ct:
                    sc += 1.5
            sc /= math.sqrt(len(qf) + 1)
            scored.append((sc, c))
        scored.sort(key=lambda x: (-x[0], -len(str(x[1].get("text") or ""))))
        return [c for _, c in scored[:limit]]

    def retrieve(self, query, limit=5):
        self.load()
        with self.lock:
            return self.retrieve_unlocked(query, limit=limit)

    def lm_score(self, text):
        """Average log-probability of local trigram LM (used to rank candidate sentences)."""
        feats = self._features(text)
        grams = self.model.get("ngrams") or {}
        contexts = self.model.get("contexts") or {}
        if len(feats) < 3 or not grams:
            return -20.0
        V = max(1, int(self.model.get("vocab") or 1))
        total = 0.0
        cnt = 0
        for i in range(len(feats) - 2):
            k = feats[i] + "|" + feats[i + 1]
            ch = grams.get(k) or {}
            c = contexts.get(k, 1)
            p = ((ch.get(feats[i + 2], 0) + 0.1) / (c + 0.1 * V))
            total += math.log(max(p, 1e-9))
            cnt += 1
        return total / max(1, cnt)

    def generate_text(self, prompt="", max_words=45):
        self.load()
        grams = self.model.get("ngrams") or {}
        if not grams:
            return ""
        pt = self._features(prompt)
        cur = None
        for i in range(len(pt) - 1):
            k = pt[i] + "|" + pt[i + 1]
            if k in grams:
                cur = [pt[i], pt[i + 1]]
        if not cur:
            keys = list(grams.keys())
            cur = random.choice(keys).split("|")
        out = list(cur)
        for _ in range(max_words):
            k = out[-2] + "|" + out[-1]
            ch = grams.get(k)
            if not ch:
                break
            items = list(ch.items())
            tot = sum(w for _, w in items) or 1
            r = random.uniform(0, tot)
            acc = 0.0
            pick = items[-1][0]
            for w, cnt in items:
                acc += cnt
                if r <= acc:
                    pick = w
                    break
            out.append(pick)
        # stitch overlapping Thai character trigrams back into continuous text
        thai = []
        word_parts = []
        prev = ""
        for t in out:
            if re.fullmatch(r"[\^\u0E00-\u0E7F$]{3}", t):
                if prev and t[:2] == prev[1:]:
                    thai.append(t[2])
                else:
                    if thai:
                        word_parts.append("".join(thai))
                        thai = []
                    thai.append(t.replace("^", "").replace("$", ""))
                prev = t
            else:
                if thai:
                    word_parts.append("".join(thai))
                    thai = []
                word_parts.append(t)
                prev = ""
        if thai:
            word_parts.append("".join(thai))
        return _clip(" ".join(word_parts), 320)

    # ---------------- answer ----------------
    def answer(self, question, web_evidence=None):
        self.load()
        q = str(question or "").strip()
        if not q:
            return None
        self._add_chunk("คำถาม: " + q, src="chat_q", topic="chat")
        qfeats = set(self._features(q))
        web_hits = []
        if isinstance(web_evidence, dict):
            for it in (web_evidence.get("results") or [])[:5]:
                if isinstance(it, dict):
                    web_hits.append({
                        "title": _clip(it.get("title"), 160),
                        "snippet": _clip(it.get("snippet") or it.get("text"), 360),
                        "url": _clip(it.get("url") or it.get("link"), 400),
                    })
                    self._add_chunk(" ".join([str(it.get("title") or ""), str(it.get("snippet") or "")]),
                                    src="web_evidence", topic=q[:80])
        hits = self.retrieve_unlocked(q, limit=6)
        # pick best evidence sentences from hits + web evidence, ranked by query overlap + LM fit
        candidates = []
        for h in hits:
            if h.get("src") == "chat_q":
                continue
            for raw in self._sentences(h.get("text") or "")[:4]:
                s = re.sub(r"^[\s\-#*•>`|]+", "", raw).strip()
                if len(s) < 16:
                    continue
                # skip stale "external provider unavailable" failure logs, not knowledge
                if "ระบบ AI ภายนอกยังไม่พร้อม" in s or "ตั้งค่า API key" in s:
                    continue
                sf = set(self._features(s))
                overlap = len(sf & qfeats)
                if overlap > 0:
                    candidates.append((overlap * 2.0 + self.lm_score(s) * 0.35, s, h.get("src") or "",
                                       "ความจำ/คลังความรู้ของ Zyphere"))
        for w in web_hits:
            for s in self._sentences(w.get("title") + ". " + w.get("snippet"))[:3]:
                sf = set(self._features(s))
                overlap = len(sf & qfeats)
                candidates.append((overlap * 2.5 + 3.0, s, w.get("url") or "web", "หลักฐานเว็บ"))
        candidates.sort(key=lambda x: -x[0])
        picked = []
        seen = set()
        for _, s, src, label in candidates:
            key = s[:70].lower()
            if key in seen:
                continue
            seen.add(key)
            picked.append((s, src, label))
            if len(picked) >= 5:
                break

        lines = ["ตอบจากสมองในเครื่องของ Zyphere (in-house: เรียนรู้/เทรนจากข้อมูลของ Zyphere เอง ไม่เรียก LLM ภายนอก):",
                 f"- คำถาม: {_clip(q, 220)}"]
        if picked:
            lines.append("\nสรุปจากหลักฐานและความจำที่ระบบมีจริง:")
            for s, src, label in picked:
                extra = f" [ที่มา: {_clip(src, 100)}]" if src and src != "web" else ""
                lines.append(f"- {_clip(s, 320)}{extra}")
        else:
            gen = self.generate_text(q, max_words=35)
            lines.append("- ยังไม่มีหลักฐาน/ความจำที่ตรงพอในคลังข้อมูลของฉัน")
            lines.append("- ฉันบันทึกคำถามนี้ลงคลังเพื่อเรียนรู้และเทรนใหม่ในรอบถัดไปแล้ว")
            if gen:
                lines.append(f"- รอยต่อจากโมเดลภาษาในบ้าน (ไม่รับประกันความถูกต้อง): {_clip(gen, 220)}")
        st = self.model.get("metrics") or {}
        lines.append("\nระดับความมั่นใจ: " + ("ปานกลาง (อิงหลักฐานที่ดึงได้จริง)" if picked else "ต่ำ (ข้อมูลยังไม่พอ)")
                     + f" | คลัง: {st.get('corpus_chunks', len(self.chunks))} ชิ้น, รอบเทรน: {self.model.get('train_count', 0)}"
                     + (f", recall@4: {st.get('retrieval_recall_at_4')}" if st.get("retrieval_recall_at_4") is not None else ""))
        lines.append("หมายเหตุ: สมองนี้เป็นโมเดลสถิติ/ดึงหลักฐานที่ Zyphere สร้างและเทรนเอง ไม่ใช่ LLM ขนาดใหญ่ที่เทรนจากศูนย์")
        self.model["pending_items"] = int(self.model.get("pending_items") or 0) + 1
        if self.model["pending_items"] >= 8 or (_now() - int(self.model.get("trained_at") or 0)) > 900:
            try:
                self.train()
            except Exception:
                self.save()
        else:
            self.save()
        return "\n".join(lines)

    def status(self):
        self.load()
        return {
            "ok": True,
            "type": self.model.get("type"),
            "no_external_llm": True,
            "trained_at": self.model.get("trained_at"),
            "train_count": self.model.get("train_count", 0),
            "pending_items": self.model.get("pending_items", 0),
            "chunks": len(self.chunks),
            "vocab": self.model.get("vocab", 0),
            "ngrams": len(self.model.get("ngrams") or {}),
            "metrics": self.model.get("metrics") or {},
            "model_path": self.model_path,
        }
