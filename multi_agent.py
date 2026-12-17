"""Zyphere Multi-Agent Orchestration (MAO).

Specialised agents run in a fixed, auditable pipeline:

  Planner   -> breaks the problem into sub-questions and search queries
  Researcher-> pulls evidence from web/academic/Wikipedia/knowledge/repo tools
  Analyst   -> deep reasoning map + candidate answer (optional ensemble LLM)
  Critic    -> attacks the candidate: overclaims, missing limits, contradictions
  Verifier  -> checks claims against collected evidence, assigns confidence
  Synthesizer-> merges candidates into one final, evidence-aware answer

Every step is returned in ``trace`` so the result can be inspected. The system
works offline; if LLM provider keys are configured (via environment variables
in ``brain_ensemble``), it uses them as an optional "thinking teacher".
No secrets are stored in this module.
"""
from __future__ import annotations

import re
import time

AGENTS = {
    "planner": "แยกโจทย์เป็น sub-questions และวางแผนค้นหา",
    "researcher": "ดึงหลักฐานจากฐานข้อมูลภายนอกและคลังความรู้",
    "analyst": "สร้าง reasoning map และคำตอบเบื้องต้น",
    "critic": "ตรวจหา overclaim / ตรรกะหลุด / หลักฐานตรงข้าม",
    "verifier": "เทียบคำกล่าวอ้างกับหลักฐาน ให้คะแนนความเชื่อมั่น",
    "synthesizer": "สังเคราะห์คำตอบสุดท้ายพร้อมข้อจำกัด",
}
_BLOCK = ("พนัน", "casino", "gambling", "บาคาร่า", "สล็อต", "ผิดกฎหมาย", "ฆ่า", "ระเบิด")
_TOKEN_RE = re.compile(r"[A-Za-z0-9\u0E00-\u0E7F]{2,}", re.UNICODE)


def _tokens(text):
    return set(t.lower() for t in _TOKEN_RE.findall(str(text or "")))


def _clip(text, limit=800):
    return " ".join(str(text or "").split())[:limit]


class MultiAgentSystem:
    def __init__(self, reasoning=None, knowledge=None, safety=None, llm_fn=None, max_evidence=10):
        self.reasoning = reasoning
        self.knowledge = knowledge
        self.safety = safety
        self.llm_fn = llm_fn or self._default_llm
        self.max_evidence = int(max_evidence or 10)

    def status(self):
        return {
            "ok": True,
            "agents": [{"role": k, "role_description": v} for k, v in AGENTS.items()],
            "reasoning": bool(self.reasoning),
            "knowledge": bool(self.knowledge),
            "safety": bool(self.safety),
            "llm_teacher": self._llm_available(),
            "version": "mao-1.0",
        }

    # ------------------------------------------------------------------ solve
    def solve(self, problem, context=None, use_llm=True, rounds=1, sources=None):
        p = _clip(problem, 1200)
        if not p:
            return {"ok": False, "error": "missing problem"}
        if any(b in p.lower() for b in _BLOCK):
            return {"ok": False, "error": "งดเด็ดขาด: โจทย์ผิดกฎหมาย/ความรุนแรง"}

        if self.safety:
            try:
                dec = self.safety.evaluate(p, "multi_agent")
                if isinstance(dec, dict) and str(dec.get("decision") or "").upper() == "BLOCK":
                    return {"ok": False, "error": "blocked by safety", "safety": dec}
            except Exception:
                pass

        trace = []
        started = time.time()

        # 1. Planner
        plan = self._planner(p)
        trace.append(self._step("planner", plan))

        # 2. Researcher
        evidence = self._researcher(p, plan, context, sources)
        trace.append(self._step("researcher", {"evidence_count": len(evidence),
                                               "evidence": evidence[:self.max_evidence]}))

        # 3. Analyst
        analysis = self._analyst(p, plan, evidence, use_llm)
        trace.append(self._step("analyst", analysis))

        # 4. Critic
        critique = self._critic(p, analysis, evidence)
        trace.append(self._step("critic", critique))

        # 5. Verifier
        verification = self._verifier(p, analysis, evidence, critique)
        trace.append(self._step("verifier", verification))

        # 6. Synthesizer
        final = self._synthesizer(p, analysis, critique, verification, evidence, use_llm, int(rounds or 1))
        trace.append(self._step("synthesizer", final))

        return {
            "ok": True,
            "problem": p,
            "plan": plan,
            "evidence": evidence[:self.max_evidence],
            "analysis": analysis,
            "critique": critique,
            "verification": verification,
            "final": final,
            "answer": final.get("answer", ""),
            "confidence": final.get("confidence", verification.get("confidence", {})),
            "trace": trace,
            "rounds": int(rounds or 1),
            "llm_used": bool(analysis.get("llm_used") or final.get("llm_used")),
            "elapsed_ms": int((time.time() - started) * 1000),
        }

    def _step(self, agent, output):
        return {"agent": agent, "role": AGENTS.get(agent, ""), "output": output,
                "t": int(time.time())}

    # ---------------------------------------------------------------- planner
    def _planner(self, p):
        parts = [x.strip() for x in re.split(r"[?？.!?\n,;]|\s+แล้ว\s+|\s*(?:แต่|หรือ)\s+", p) if x.strip()]
        parts = [_clip(x, 180) for x in parts[:8]] or [_clip(p, 180)]
        queries = []
        for x in parts[:4]:
            queries.append(x)
            if self.reasoning and hasattr(self.reasoning, "think_prompt"):
                break
        return {
            "sub_questions": parts,
            "search_queries": queries[:5],
            "methods": list(getattr(self.reasoning, "methods", []) or [
                "mece", "first_principles", "claim_evidence", "causal", "inversion"]),
            "strategy": "แยกโจทย์ → เก็บหลักฐานหลายแหล่ง → วิเคราะห์ → โต้แย้ง → ตรวจสอบ → สังเคราะห์",
        }

    # -------------------------------------------------------------- researcher
    def _researcher(self, p, plan, context=None, sources=None):
        out = []
        seen = set()
        errors = {}

        def add(items):
            for x in items or []:
                if not isinstance(x, dict):
                    x = {"text": x}
                text = _clip(x.get("text") or x.get("snippet") or x.get("summary") or
                             x.get("content") or x.get("title"), 700)
                if not text:
                    continue
                key = (x.get("url") or "").lower() or text.casefold()[:180]
                if key in seen:
                    continue
                seen.add(key)
                out.append({
                    "text": text,
                    "title": _clip(x.get("title"), 180),
                    "url": _clip(x.get("url") or x.get("link"), 300),
                    "source": _clip(x.get("source") or x.get("provider") or x.get("agent") or "context", 80),
                    "reliability": str(x.get("reliability") or "C")[:1].upper(),
                    "score": float(x.get("score") or x.get("rank") or 0),
                })

        # Caller-supplied context first (highest trust from the app).
        add(self._context_to_evidence(context))

        if self.knowledge:
            for q in (plan.get("search_queries") or [p])[:4]:
                try:
                    res = self.knowledge.search_all(q, 4, sources)
                    add(res.get("results") or [])
                    if res.get("errors"):
                        errors.update(res["errors"])
                except Exception as e:
                    errors["search_all"] = _clip(e, 160)
            try:
                add(self.knowledge.search_knowledge(p, 5).get("items") or [])
                add(self.knowledge.search_repo(p, 4).get("results") or [])
            except Exception as e:
                errors["knowledge"] = _clip(e, 160)

        out.sort(key=lambda x: -x["score"])
        return out[:self.max_evidence]

    @staticmethod
    def _context_to_evidence(context):
        if not context:
            return []
        if isinstance(context, str):
            return [{"text": context, "source": "context", "reliability": "B"}]
        if isinstance(context, (list, tuple)):
            return list(context)
        if not isinstance(context, dict):
            return []
        out = []
        for key, value in context.items():
            if value is None:
                continue
            if isinstance(value, str):
                out.append({"text": value, "source": "context:" + key, "reliability": "B"})
            elif isinstance(value, (list, tuple)):
                for x in value[:10]:
                    if isinstance(x, dict):
                        out.append({**x, "source": x.get("source") or "context:" + key})
                    elif x:
                        out.append({"text": x, "source": "context:" + key, "reliability": "B"})
        return out

    # ---------------------------------------------------------------- analyst
    def _analyst(self, p, plan, evidence, use_llm):
        reasoning_map = None
        if self.reasoning and hasattr(self.reasoning, "solve"):
            try:
                r = self.reasoning.solve(p, evidence=evidence, depth="deep")
                if r.get("ok"):
                    reasoning_map = r
            except Exception:
                pass
        if reasoning_map is None:
            reasoning_map = {"ok": True, "problem": p,
                             "decomposition": {"parts": plan.get("sub_questions") or [p]},
                             "reminder": "แยกโจทย์ → หาหลักฐาน → ทดสอบตรงข้าม"}

        candidates = []
        llm_used = False
        if use_llm and self.llm_fn:
            prompt = ""
            if self.reasoning and hasattr(self.reasoning, "think_prompt"):
                prompt = self.reasoning.think_prompt(p, evidence)
            else:
                prompt = "วิเคราะห์โจทย์ต่อไปนี้พร้อมแสดงหลักฐาน:\n" + p
            got = self._call_llm([
                {"role": "system", "content": "คุณเป็นนักวิเคราะห์ของ Zyphere ตอบภาษาไทย ห้ามแต่งหลักฐาน"},
                {"role": "user", "content": prompt},
            ])
            if got:
                candidates.append({"source": "analyst_llm", **got})
                llm_used = True

        synthesis = None
        if candidates and self.reasoning and hasattr(self.reasoning, "synthesize"):
            try:
                synthesis = self.reasoning.synthesize(candidates, evidence, p)
            except Exception:
                synthesis = None

        draft = (synthesis or {}).get("text") or \
                 (reasoning_map.get("answer_draft") or "ยังไม่มีคำตอบที่ผ่านการตรวจสอบ")
        return {"reasoning_map": reasoning_map, "candidates": candidates,
                "synthesis": synthesis, "draft": draft, "llm_used": llm_used}

    # ----------------------------------------------------------------- critic
    def _critic(self, p, analysis, evidence):
        draft = analysis.get("draft") or ""
        issues = []
        if self.reasoning and hasattr(self.reasoning, "critique"):
            try:
                c = self.reasoning.critique(draft, evidence, p)
                issues.extend(c.get("issues") or [])
                score = c.get("score", 60)
                verdict = c.get("verdict", "ปรับปรุง")
            except Exception as e:
                score, verdict = 60, "ปรับปรุง"
                issues.append({"severity": "low", "issue": "critique unavailable: " + _clip(e, 100)})
        else:
            score, verdict = 60, "ปรับปรุง"

        # Deterministic sanity checks.
        ev_blob = " ".join(str(x.get("text") or "") for x in evidence)
        if re.search(r"(แน่นอน|100%|ต้องเป็น|always|never)", draft, re.I) and not ev_blob:
            issues.append({"severity": "high", "issue": "กล่าวอ้างเด็ดขาดโดยไม่มีหลักฐาน"})
            score -= 20
        if not any(k in draft for k in ("ไม่", "ข้อจำกัด", "ยัง", "ควรตรวจ", "ความเสี่ยง")):
            issues.append({"severity": "low", "issue": "ไม่มีข้อจำกัด/ความไม่แน่นอนในคำตอบ"})
            score -= 8
        score = max(0, min(100, score))

        followup = []
        for q in (analysis.get("reasoning_map", {}).get("next_steps") or [])[:3]:
            followup.append(q)
        return {"score": score, "verdict": verdict if score >= 60 else "ไม่ผ่าน",
                "issues": issues[:10], "must_fix": [i["issue"] for i in issues if
                                                     isinstance(i, dict) and i.get("severity") == "high"],
                "followup_checks": followup}

    # --------------------------------------------------------------- verifier
    def _verifier(self, p, analysis, evidence, critique):
        ev_tokens = set()
        for x in evidence:
            ev_tokens |= _tokens(x.get("text"))
        claims = (analysis.get("reasoning_map") or {}).get("claims") or []
        if not claims:
            claims = [{"claim": x, "kind": "ข้อความ"} for x in
                      (analysis.get("reasoning_map", {}).get("decomposition", {}).get("parts") or [p])]
        supported, unsupported = [], []
        for c in claims:
            text = c.get("claim") if isinstance(c, dict) else str(c)
            hit = len(_tokens(text) & ev_tokens)
            (supported if hit >= 2 else unsupported).append({"claim": _clip(text, 220), "evidence_hits": hit})

        reliability = {"A": 1.0, "B": 0.75, "C": 0.5, "D": 0.25}
        quality = (sum(reliability.get(str(x.get("reliability", "C"))[:1], 0.4)
                       for x in evidence[:8]) / len(evidence[:8])) if evidence else 0.0
        ratio = len(supported) / max(1, len(claims))
        score = round(max(0.1, min(0.95, 0.2 + quality * 0.45 + ratio * 0.35 -
                                   0.05 * len(critique.get("must_fix") or []))), 2)
        return {
            "supported": supported[:8],
            "unsupported": unsupported[:8],
            "sources": sorted({x.get("source") for x in evidence if x.get("source")})[:10],
            "source_quality": round(quality, 2),
            "support_ratio": round(ratio, 2),
            "confidence": {"score": score,
                           "label": "สูง" if score >= 0.75 else ("กลาง" if score >= 0.5 else "ต่ำ")},
            "verdict": "ผ่าน" if score >= 0.6 and not critique.get("must_fix") else "ต้องตรวจเพิ่ม",
        }

    # ------------------------------------------------------------ synthesizer
    def _synthesizer(self, p, analysis, critique, verification, evidence, use_llm, rounds):
        candidates = list(analysis.get("candidates") or [])
        merged = (analysis.get("synthesis") or {}).get("text")
        draft = merged or analysis.get("draft") or ""
        conf = verification.get("confidence", {})
        llm_used = bool(analysis.get("llm_used"))

        # Optional second round: ask the LLM to revise using the critique.
        if rounds > 1 and use_llm and self.llm_fn and draft:
            got = self._call_llm([
                {"role": "system", "content": "แก้คำตอบตามข้อวิจารณ์ ห้ามแต่งหลักฐาน ตอบภาษาไทย"},
                {"role": "user", "content": "โจทย์:\n%s\n\nคำตอบเดิม:\n%s\n\nข้อวิจารณ์:%s\n\nหลักฐาน:%s" % (
                    p, _clip(draft, 1600), critique.get("issues") or [],
                    _clip(" | ".join(str(x.get("text")) for x in evidence[:6]), 1600))},
            ])
            if got and got.get("text"):
                draft = got["text"]
                candidates.append({"source": "revision_llm", **got})
                llm_used = True

        sources = []
        for x in evidence[:6]:
            label = x.get("source") or "แหล่งข้อมูล"
            if x.get("url"):
                label += " (" + x["url"][:90] + ")"
            if label not in sources:
                sources.append(label)

        lines = ["สรุป", _clip(draft, 1800), ""]
        if sources:
            lines.append("แหล่งข้อมูลที่ใช้")
            lines += ["- " + s for s in sources]
        else:
            lines.append("แหล่งข้อมูล: ยังไม่มีหลักฐานภายนอก — ข้อมูลนี้เป็นโครงสร้างการคิดเท่านั้น")
        if critique.get("must_fix"):
            lines.append("")
            lines.append("ข้อควรระวัง")
            lines += ["- " + x for x in critique["must_fix"][:3]]
        checks = critique.get("followup_checks") or []
        if checks:
            lines.append("")
            lines.append("ควรตรวจเพิ่ม")
            lines += ["- " + str(x) for x in checks[:3]]
        lines.append("")
        lines.append("ความเชื่อมั่น: %s (%s/100 · ตรวจหลักฐาน %.0f%%)" %
                     (conf.get("label", "ต่ำ"), conf.get("score", 0.1),
                      verification.get("support_ratio", 0) * 100))

        return {"answer": "\n".join(lines), "draft": _clip(draft, 2400),
                "candidates": len(candidates), "llm_used": llm_used,
                "confidence": conf, "verification": verification.get("verdict")}

    # -------------------------------------------------------------------- llm
    def _llm_available(self):
        try:
            from brain_ensemble import load_keys
            return bool(load_keys())
        except Exception:
            return False

    def _default_llm(self, messages):
        try:
            from brain_ensemble import load_keys, ensemble
            if not load_keys():
                return None
            res = ensemble(messages, want_synthesis=False)
            if res.get("ok") and res.get("text"):
                return {"text": res["text"], "sources": res.get("sources") or []}
        except Exception:
            return None
        return None

    def _call_llm(self, messages):
        if not self.llm_fn:
            return None
        try:
            res = self.llm_fn(messages)
            if isinstance(res, str):
                return {"text": res, "sources": []}
            if isinstance(res, dict) and res.get("text"):
                return res
        except Exception:
            return None
        return None
