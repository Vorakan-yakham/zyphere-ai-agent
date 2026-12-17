"""Zyphere Advanced Reasoning Engine.

Layered on top of the original ``ReasoningEngine`` (``reasoning.py``), this
module turns a hard problem into an auditable reasoning package:

- MECE decomposition + first-principles facts
- claim / evidence / assumption mapping (fact vs opinion vs theory vs guess)
- causal chains, second-order effects, inversion and counterfactual tests
- contradiction detection and confidence scoring
- critique + synthesis helpers used by the Multi-Agent system

Works fully offline. When evidence from web/search/knowledge tools is supplied,
it is ranked by source reliability and used to raise or lower confidence.
No API keys or secrets are stored here.
"""
from __future__ import annotations

import re
import time
from collections import Counter

# Reliability ranking used when evidence arrives from external tools.
RELIABILITY = {"A": 1.0, "B": 0.75, "C": 0.5, "D": 0.25}
BLOCK = ("พนัน", "casino", "gambling", "บาคาร่า", "สล็อต", "ผิดกฎหมาย", "ฆ่า", "ระเบิด")
UNCERTAIN = ("อาจ", "อาจจะ", "น่าจะ", "probably", "maybe", "might", "possibly", "ดูเหมือน")
STRONG = ("แน่นอน", "100%", "always", "never", "ต้องเป็น", "พิสูจน์แล้ว", "แน่ชัด")

_TOKEN_RE = re.compile(r"[A-Za-z0-9\u0E00-\u0E7F]{2,}", re.UNICODE)


def _tokens(text) -> list[str]:
    if not text:
        return []
    return [t.lower() for t in _TOKEN_RE.findall(str(text))]


def _clip(text, limit=600):
    s = " ".join(str(text or "").split())
    return s[:limit]


def _evidence_items(evidence):
    """Normalise evidence from search tools, RAG, or caller-provided dicts."""
    if not evidence:
        return []
    if isinstance(evidence, dict):
        evidence = evidence.get("results") or evidence.get("items") or evidence.get("evidence") or []
    if isinstance(evidence, str):
        evidence = [{"text": evidence, "source": "user", "reliability": "C"}]
    out = []
    for item in evidence or []:
        if not isinstance(item, dict):
            item = {"text": item}
        text = _clip(item.get("text") or item.get("summary") or item.get("snippet") or
                     item.get("content") or item.get("title") or item.get("body"), 800)
        if not text:
            continue
        out.append({
            "text": text,
            "title": _clip(item.get("title"), 180),
            "url": _clip(item.get("url") or item.get("link"), 300),
            "source": _clip(item.get("source") or item.get("provider") or "external", 80),
            "reliability": str(item.get("reliability") or item.get("grade") or "C")[:1].upper(),
        })
    return out


class AdvancedReasoningEngine:
    """Deterministic deep-reasoning scaffold with evidence-aware scoring."""

    def __init__(self, base=None):
        self.base = base
        self.methods = [
            "mece", "first_principles", "claim_evidence", "causal",
            "second_order", "inversion", "counterfactual", "confidence",
        ]

    def status(self):
        return {"ok": True, "methods": self.methods,
                "base_engine": bool(self.base), "version": "advanced-1.0"}

    # ------------------------------------------------------------------ solve
    def solve(self, problem, evidence=None, depth="deep"):
        p = _clip(problem, 1200)
        if not p:
            return {"ok": False, "error": "missing problem"}
        if any(b in p.lower() for b in BLOCK):
            return {"ok": False, "error": "งดเด็ดขาด: โจทย์ผิดกฎหมาย/ความรุนแรง"}

        ev = _evidence_items(evidence)
        base_map = None
        if self.base and hasattr(self.base, "solve"):
            try:
                base_map = self.base.solve(p).get("thinking_map")
            except Exception:
                base_map = None

        parts = self._parts(p)
        claims = self._claims(p, ev)
        assumptions = self._assumptions(p)
        causal = self._causal(p, ev, parts)
        second_order = self._second_order(p, parts)
        inversion = self._inversion(p)
        counterfactual = self._counterfactual(p)
        verification = self._verification(p, ev, claims)
        confidence = self._confidence(p, ev, claims, verification)

        result = {
            "ok": True,
            "problem": p,
            "depth": depth,
            "base_thinking_map": base_map,
            "decomposition": {"parts": parts, "mece_check": self._mece_check(parts)},
            "claims": claims,
            "assumptions": assumptions,
            "evidence": ev[:12],
            "causal_chain": causal,
            "second_order": second_order,
            "inversion": inversion,
            "counterfactual": counterfactual,
            "verification": verification,
            "confidence": confidence,
            "answer_draft": self._answer_draft(p, claims, ev, verification, confidence),
            "next_steps": verification["missing_checks"],
            "methods": self.methods,
            "reminder": "แยกโจทย์ → ระบุหลักฐาน → ทดสอบตรงข้าม → สรุปพร้อมระดับความเชื่อมั่น",
            "t": int(time.time()),
        }
        return result

    # --------------------------------------------------------------- critique
    def critique(self, answer, evidence=None, problem=""):
        a = _clip(answer, 2000)
        if not a:
            return {"ok": False, "error": "missing answer"}
        ev = _evidence_items(evidence)
        issues = []
        score = 100

        strong_hits = [w for w in STRONG if w.lower() in a.lower()]
        if strong_hits and not ev:
            issues.append({"severity": "high", "issue": "ใช้คำยืนยัน strong (%s) แต่ไม่มีหลักฐานแนบ" %
                           ", ".join(strong_hits[:3])})
            score -= 35

        ev_blob = " ".join(x["text"] for x in ev).lower()
        ev_tokens = set(_tokens(ev_blob))
        ans_tokens = set(_tokens(a))
        shared = len(ans_tokens & ev_tokens)
        if ev and shared < 2:
            issues.append({"severity": "medium", "issue": "คำตอบแทบไม่แตะหลักฐานที่ให้มา"})
            score -= 20

        if not any(w in a for w in ("ไม่", "ข้อจำกัด", "ความเสี่ยง", "ยังไม่", "ควรตรวจ")):
            issues.append({"severity": "low", "issue": "ไม่กล่าวถึงข้อจำกัด/ความไม่แน่นอน"})
            score -= 10

        if problem and len(set(_tokens(problem)) & ans_tokens) < 1:
            issues.append({"severity": "medium", "issue": "คำตอบอาจหลุดจากโจทย์เดิม"})
            score -= 15

        score = max(0, min(100, score))
        return {
            "ok": True,
            "score": score,
            "verdict": "ผ่าน" if score >= 75 else ("ปรับปรุง" if score >= 45 else "ไม่ผ่าน"),
            "issues": issues,
            "supported_terms": shared,
            "evidence_count": len(ev),
            "prompt_to_fix": ("ปรับคำตอบต่อไปนี้: ลดคำกล่าวอ้างเกินหลักฐาน, ระบุข้อจำกัด, "
                              "และแยกข้อเท็จจริง/สมมติฐานให้ชัด\n\n" + a[:1200]),
        }

    # ------------------------------------------------------------- synthesize
    def synthesize(self, candidates, evidence=None, problem=""):
        """Merge multiple agent/LLM answers into one evidence-weighted answer."""
        if isinstance(candidates, dict):
            candidates = list(candidates.values())
        items = []
        for c in candidates or []:
            if isinstance(c, dict):
                text = _clip(c.get("text") or c.get("answer") or c.get("content") or c.get("output"), 2400)
                source = c.get("source") or c.get("agent") or "candidate"
            else:
                text, source = _clip(c, 2400), "candidate"
            if text:
                items.append({"text": text, "source": source})

        if not items:
            return {"ok": False, "error": "no candidates"}

        ev = _evidence_items(evidence)
        ev_tokens = set(_tokens(" ".join(x["text"] for x in ev)))
        ranked = []
        for it in items:
            toks = set(_tokens(it["text"]))
            support = len(toks & ev_tokens)
            critique = self.critique(it["text"], ev, problem)
            score = support * 2 + critique["score"] * 0.4 + min(len(it["text"]), 1200) / 400.0
            ranked.append({**it, "support": support, "critique_score": critique["score"],
                           "score": round(score, 2)})
        ranked.sort(key=lambda x: -x["score"])

        # Agreement = token overlap across the top answers (higher = safer).
        top = ranked[:3]
        sets = [set(_tokens(x["text"])) for x in top] or [set()]
        union = set().union(*sets) or set()
        agreement = round(len(set.intersection(*sets)) / max(1, len(union)), 3) if union else 0.0

        best = ranked[0]
        extras = []
        for x in ranked[1:]:
            for line in re.split(r"(?<=[.!?。？])\s+|\n+", x["text"]):
                line = _clip(line, 220)
                s = set(_tokens(line))
                if len(s) >= 4 and len(s & ev_tokens) >= 1 and line not in best["text"] and line not in extras:
                    extras.append(line)
            if len(extras) >= 3:
                break
        text = best["text"] + ("\n\nหลักฐานเสริมจากผู้ช่วยอื่น:\n- " + "\n- ".join(extras) if extras else "")
        return {"ok": True, "text": text, "ranked": ranked, "agreement": agreement,
                "confidence": round(min(0.95, 0.45 + agreement + min(len(ev), 8) * 0.03), 2)}

    def think_prompt(self, problem, evidence=None):
        ev = _evidence_items(evidence)
        block = "\n".join("- [%s] %s (%s)" % (x["reliability"], x["text"][:350], x["source"])
                          for x in ev[:8]) or "(ยังไม่มีหลักฐานภายนอก — ให้ระบุว่ายังไม่รู้)"
        return (
            "คุณเป็นนักให้เหตุผลหลักของ Zyphere จงแก้โจทย์ยากต่อไปนี้ด้วยโครงสร้างที่ตรวจสอบได้:\n"
            + _clip(problem, 800) +
            "\n\nหลักฐานที่รวบรวมได้:\n" + block +
            "\n\nทำตามลำดับ: แยกโจทย์แบบ MECE → แยก ข้อเท็จจริง/ความเห็น/สมมติฐาน/ทฤษฎี → "
            "สร้าง causal chain → คิดผลลัพธ์ลำดับที่ 2 → ทดสอบ inversion และ counterfactual → "
            "สรุปพร้อมระดับความเชื่อมั่นและสิ่งที่ยังต้องตรวจเพิ่ม ห้ามแต่งหลักฐาน "
            "ห้ามใช้เนื้อหาผิดกฎหมาย/พนัน ตอบภาษาไทย กระชับแต่ลึก"
        )

    # --------------------------------------------------------------- internals
    @staticmethod
    def _parts(p):
        chunks = [x.strip() for x in re.split(r"[?？.!?\n,;]|\s+แล้ว\s+|\s*(?:แต่|หรือ)\s+", p) if x.strip()]
        return [_clip(x, 180) for x in chunks[:12]] or [_clip(p, 180)]

    @staticmethod
    def _mece_check(parts):
        toks = [_tokens(x) for x in parts]
        overlaps = []
        for i in range(len(toks)):
            for j in range(i + 1, len(toks)):
                shared = set(toks[i]) & set(toks[j])
                if len(shared) >= 3:
                    overlaps.append({"parts": [i + 1, j + 1], "shared": sorted(shared)[:6]})
        return {"exclusive": not overlaps, "overlaps": overlaps[:5],
                "note": "ไม่มีส่วนซ้ำชัดเจน" if not overlaps else "มีส่วนทับซ้อน ควรแยกใหม่"}

    def _claims(self, p, ev):
        ev_blob = " ".join(x["text"] for x in ev).lower()
        ev_toks = set(_tokens(ev_blob))
        claims = []
        for part in self._parts(p)[:8]:
            toks = set(_tokens(part))
            support = len(toks & ev_toks)
            if any(w in part.lower() for w in UNCERTAIN) or support == 0:
                kind = "สมมติฐาน/คำถาม"
                confidence = "ต่ำ-กลาง"
            elif support >= 3:
                kind = "ข้อเท็จจริงที่มีหลักฐานสนับสนุน"
                confidence = "กลาง-สูง"
            else:
                kind = "ข้อความที่ต้องตรวจสอบ"
                confidence = "กลาง"
            claims.append({"claim": part, "kind": kind, "confidence": confidence,
                           "evidence_support": support})
        return claims

    @staticmethod
    def _assumptions(p):
        out = []
        for marker in ("เนื่องจาก", "เพราะ", "สมมติ", "assuming", "because", "เพื่อให้"):
            if marker.lower() in p.lower():
                out.append({"assumption": marker,
                            "question": "ข้อสมมตินี้พิสูจน์ได้หรือไม่? ถ้าไม่จริง ผลลัพธ์เปลี่ยนไหม?"})
        if not out:
            out.append({"assumption": "(ยังไม่ระบุสมมติฐาน)",
                        "question": "มีอะไรที่เรายังไม่รู้แต่กำหนดไว้เงียบ ๆ?"})
        return out[:6]

    @staticmethod
    def _causal(p, ev, parts):
        ev_blob = " ".join(x["text"] for x in ev)
        nodes = parts[:5]
        chain = []
        for i, node in enumerate(nodes):
            chain.append({
                "step": i + 1,
                "node": node,
                "evidence": _clip(next((x["text"] for x in ev if _tokens(node) and
                                        set(_tokens(node)) & set(_tokens(x["text"]))), ""), 220),
            })
        return {
            "chain": chain,
            "alternative_explanations": [
                "ตัวแปรอื่นที่อธิบายผลเดียวกันได้",
                "การเลือกตัวอย่าง/ข้อมูลที่ไม่เป็นตัวแทน (selection bias)",
                "ความบังเอิญที่ดูเหมือนเหตุ-ผล",
            ],
            "evidence_text": _clip(ev_blob, 500),
        }

    @staticmethod
    def _second_order(p, parts):
        return [
            {"horizon": "ทันที", "question": "ใครได้/ใครเสียจากการตัดสินใจนี้?"},
            {"horizon": "ระยะกลาง", "question": "พฤติกรรมของระบบ/คนจะปรับตัวอย่างไร after ผลแรก?"},
            {"horizon": "ระยะยาว", "question": "ผลข้างเคียงสะสมคืออะไร? มีจุดที่กลับคืนไม่ได้ไหม?"},
            {"horizon": "ความเสี่ยง", "question": "โจทย์ย่อยที่ยังไม่ถูกแก้: " + _clip(parts[-1], 120)},
        ]

    @staticmethod
    def _inversion(p):
        return {
            "question": "อะไรจะทำให้โจทย์นี้ล้มเหลวแน่นอน?",
            "failure_modes": [
                "เชื่อสมมติฐานที่ไม่มีหลักฐาน",
                "ใช้แหล่งข้อมูลเดียว/มีอคติ",
                "สรุปเกินหลักฐานที่มืออยู่",
                "มองข้ามผู้ได้รับผลกระทบ",
            ],
            "avoid_first": ["ตรวจแหล่งที่มา", "แยกข้อเท็จจริงกับความเห็น", "หาหลักฐานตรงข้าม"],
        }

    @staticmethod
    def _counterfactual(p):
        return {
            "question": "ถ้าไม่ทำทางที่กำลังคิดอยู่ ผลจะต่างกันอย่างไร?",
            "tests": [
                "ถ้าลบเหตุที่เชื่ออยู่ สิ่งที่คาดว่าจะเกิดยังเกิดไหม?",
                "ถ้าเพิ่มเหตุอื่นแทน ผลเหมือนเดิมไหม? → เหตุเดิมอาจไม่ใช่เหตุจริง",
                "ถ้าเปลี่ยนเงื่อนไขเล็กน้อย ผลพลิกไหม? → ความอ่อนไหวของคำตอบ",
            ],
        }

    def _verification(self, p, ev, claims):
        supported = sum(1 for c in claims if c["evidence_support"] >= 2)
        unverified = [c["claim"] for c in claims if c["evidence_support"] == 0]
        contradictions = []
        ev_texts = [x["text"].lower() for x in ev]
        for c in claims:
            low = c["claim"].lower()
            for text in ev_texts:
                if ("ไม่" in low and "ไม่" not in text and set(_tokens(low)) & set(_tokens(text))) or \
                   ("ไม่" in text and "ไม่" not in low and len(set(_tokens(low)) & set(_tokens(text))) >= 3):
                    contradictions.append({"claim": c["claim"], "against": _clip(text, 160)})
                    break
        checks = [
            "ตรวจสอบแหล่งต้นฉบับของหลักฐาน A/B อย่างน้อย 2 แหล่ง",
            "หาหลักฐานที่ขัดแย้งกับข้อสรุป (disconfirming evidence)",
            "ถามผู้ได้รับผลกระทบโดยตรงเพื่อตรวจสมมติฐาน",
        ]
        return {"supported_claims": supported, "unverified_claims": unverified[:6],
                "contradictions": contradictions[:5],
                "missing_checks": checks,
                "grade": "A" if ev and supported >= 2 and not contradictions else
                         ("B" if ev and not contradictions else "C")}

    def _confidence(self, p, ev, claims, verification):
        if not ev:
            return {"score": 0.35, "label": "ต่ำ (ยังไม่มีหลักฐานภายนอก)",
                    "basis": "โครงสร้างโจทย์ชัดเจน แต่ยังไม่มีข้อมูลตรวจสอบ"}
        weights = [RELIABILITY.get(x["reliability"], 0.4) for x in ev[:8]]
        source_quality = sum(weights) / len(weights)
        support_ratio = (verification["supported_claims"] / max(1, len(claims)))
        penalty = 0.12 * len(verification["contradictions"])
        score = round(max(0.1, min(0.95, 0.25 + source_quality * 0.45 + support_ratio * 0.3 - penalty)), 2)
        label = "สูง" if score >= 0.75 else ("กลาง" if score >= 0.5 else "ต่ำ")
        return {"score": score, "label": label,
                "basis": "แหล่งข้อมูล %d แห่ง เกรดเฉลี่ย %.2f ขัดแย้ง %d จุด" %
                         (len(ev), source_quality, len(verification["contradictions"]))}

    @staticmethod
    def _answer_draft(p, claims, ev, verification, confidence):
        lines = ["สรุปเบื้องต้น:", _clip(p, 260), ""]
        solid = [c for c in claims if c["evidence_support"] >= 2][:3]
        if solid:
            lines.append("สิ่งที่พอเชื่อได้:")
            lines += ["- " + c["claim"] + " [" + c["confidence"] + "]" for c in solid]
        else:
            lines.append("ยังไม่มีข้อความใดได้รับการสนับสนุนจากหลักฐานที่แน่ชัด")
        if verification["unverified_claims"]:
            lines.append("")
            lines.append("ยังต้องตรวจสอบ:")
            lines += ["- " + x for x in verification["unverified_claims"][:3]]
        lines.append("")
        lines.append("ระดับความเชื่อมั่น: %s (%s)" % (confidence["label"], confidence["basis"]))
        return "\n".join(lines)
