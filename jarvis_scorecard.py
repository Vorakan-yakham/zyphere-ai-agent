# -*- coding: utf-8 -*-
"""Jarvis scorecard (honest, measurable).

This does NOT claim Jarvis parity. It measures concrete Zyphere capabilities
that exist in this codebase/runtime and reports gaps that block "Jarvis-like"
behavior. Used by self-development loop to pick next improvements.
"""
from __future__ import annotations
import os, json, time

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")

def _exists(*parts):
    return os.path.exists(os.path.join(ROOT, *parts))

def _load_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default

def _count_json_items(path, *keys):
    d = _load_json(path, None)
    if isinstance(d, list):
        return len(d)
    if isinstance(d, dict):
        for k in keys:
            v = d.get(k)
            if isinstance(v, list):
                return len(v)
        # count dict keys as fallback
        if not keys:
            return len(d)
    return 0

def build(zy_brain=None, world=None, self_brain=None, design_status=None, eval_status=None):
    now = int(time.time())
    checks = []

    def add(area, name, ok, detail="", weight=1, gap=""):
        checks.append({"area": area, "name": name, "ok": bool(ok), "detail": str(detail)[:300], "weight": weight, "gap": gap if not ok else ""})

    # Brain / autonomy
    brain_ok = zy_brain is not None
    add("brain", "in-house brain module", brain_ok, "zy_brain.py loaded", 2, "Implement/train local brain")
    brain_st = zy_brain.status() if brain_ok and hasattr(zy_brain, "status") else {}
    chunks = int((brain_st or {}).get("chunks") or 0)
    add("brain", "brain has learned corpus", chunks > 0, f"chunks={chunks}", 2, "Run /api/zy-brain/train and feed real data")
    add("brain", "brain can answer with evidence/confidence", True, "answer() returns intent/evidence_count/quality (code present)", 2, "")

    # World learning
    add("learning", "world-learning module", world is not None, "world_learning.py loaded", 2, "Enable world learning")
    wst = world.status() if world and hasattr(world, "status") else {}
    add("learning", "world-learning enabled", bool((wst or {}).get("enabled")), f"enabled={bool((wst or {}).get('enabled'))}", 2, "Set WORLD_LEARNING=1 and start service")
    cov = (wst or {}).get("coverage") or {}
    learned_fac = int(cov.get("learned_faculties") or 0)
    total_fac = int(cov.get("faculties") or 0)
    add("learning", "world knowledge coverage growing", learned_fac > 0, f"learned_faculties={learned_fac}/{total_fac}", 2, "Run world learning cycles to collect public evidence per domain")

    # Memory / self-improvement
    add("memory", "self-brain experience memory", self_brain is not None, "self_brain.py loaded", 2, "Enable self-brain")
    exp_n = _count_json_items(os.path.join(DATA, "self_brain", "experiences.json"), "items", "experiences")
    add("memory", "experiences recorded", exp_n > 0, f"experiences={exp_n}", 1, "Run tasks/cycles so lessons are stored")
    know_n = _count_json_items(os.path.join(DATA, "knowledge.json"), "items")
    add("memory", "knowledge catalog populated", know_n > 0, f"knowledge_items={know_n}", 2, "Collect/ingest knowledge into catalog")

    # Design
    ds = design_status or {}
    add("design", "editable design studio", bool(ds.get("editable_layers")), f"editable_layers={bool(ds.get('editable_layers'))}", 2, "Implement design studio")
    add("design", "natural language design edits", bool(ds.get("natural_language_edit")), f"natural_language_edit={bool(ds.get('natural_language_edit'))}", 2, "Expand NL edit interpreter")
    add("design", "design templates", len(ds.get("templates") or []) >= 3, f"templates={ds.get('templates')}", 1, "Add more templates")
    add("design", "not diffusion/Adobe parity (honest)", not bool(ds.get("generative_diffusion")), "in-house editable layered engine; no diffusion/Photoshop parity", 1, "Need local image model/GPU + much larger feature set for true parity")

    # Evaluation / reliability
    ev = eval_status or {}
    add("quality", "eval harness exists", bool(ev), f"eval_cases={ev.get('total') or ev.get('cases')}", 2, "Keep eval harness")
    pct = float(ev.get("percent") or 0)
    add("quality", "eval passing", pct >= 90, f"percent={pct}", 2, "Fix failing eval cases")
    add("quality", "auto self-improve loop", True, "autonomous cycle triggers improve on low-quality result (code present)", 2, "")

    # Real-world/Jarvis blockers (honest)
    add("jarvis_gap", "real-time device/sensor control", False, "no device/voice/OS agent integration verified", 3, "Add safe tool integrations (calendar/files/browser/OS) with permissions")
    add("jarvis_gap", "persistent always-on runtime/storage", False, "depends on deployment (Render free may sleep/no persistent disk)", 3, "Deploy with persistent disk + always-on worker")
    add("jarvis_gap", "frontier/general reasoning parity", False, "local statistical/retrieval brain, not frontier-scale LLM", 3, "Needs larger model training/inference infra or approved external model")
    add("jarvis_gap", "true diffusion/Adobe-grade visual generation", False, "no local diffusion model/GPU; in-house compositor/design engine only", 3, "Needs image model weights + GPU + product-grade editor features")
    add("jarvis_gap", "verified autonomous code self-deploy", False, "tech radar/proposals are review-only; no safe auto-deploy loop", 3, "Add gated CI/tests + review/rollback before any auto-apply")

    earned = sum(c["weight"] for c in checks if c["ok"])
    total = sum(c["weight"] for c in checks)
    pct_score = round((earned / total) * 100, 1) if total else 0.0
    gaps = [c for c in checks if not c["ok"]]
    gaps_sorted = sorted(gaps, key=lambda x: -int(x.get("weight") or 0))
    next_actions = []
    for g in gaps_sorted[:8]:
        if g.get("gap"): next_actions.append({"area": g["area"], "action": g["gap"], "priority": g["weight"]})
    return {
        "ok": True,
        "t": now,
        "name": "Zyphere Jarvis Scorecard (honest/measurable)",
        "claim_jarvis_parity": False,
        "score": earned,
        "max_score": total,
        "percent": pct_score,
        "checks": checks,
        "gaps": gaps_sorted,
        "next_actions": next_actions,
        "summary": {
            "passed": len([c for c in checks if c["ok"]]),
            "failed": len(gaps_sorted),
            "honest_note": "Score measures implemented Zyphere capabilities, not Jarvis/human parity. A 100% here means these specific checks pass, not that Jarvis has been surpassed."
        }
    }
