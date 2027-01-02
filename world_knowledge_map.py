"""Zyphere World Knowledge Map — the learnable/developable catalogue of world domains.

Built from this project's own 46-faculty tree (faculty_expansion.TREE:
46 faculties -> 184 sub-branches -> 552 core concepts) plus public source
queries (Wikipedia, OpenAlex, Google News RSS) for each faculty.

HONEST: this is a MAP of domains Zyphere can autonomously harvest and train its
in-house brain on. It is NOT a claim that Zyphere has mastered these fields.
"""
from __future__ import annotations
import os
import json
import time
import re
from urllib.parse import quote

from faculty_expansion import TREE

# Thai -> English search hints for public sources (used to broaden recall).
# Extra practical domains (not in faculty_expansion.TREE) that Zyphere should learn/develop.
EXTRA_DOMAINS = {
    "กราฟิกคอมพิวเตอร์-3D-วีดีโอเสมือนจริง": {
        "sub_branches": ["กราฟิก 2D และองค์ประกอบศิลป์", "โมเดล 3D และวัสดุ PBR", "แสง กล้อง และเรนเดอร์", "แอนิเมชันและซิมูเลชัน", "คอมโพสิต ตัดต่อ และเสียง", "เรียลไทม์/Unreal/Virtual Production"],
        "concepts": ["raster vs vector","composition","color theory","Blender","mesh UV texture","PBR material","HDRI lighting","Cycles Eevee","keyframe animation","rigging","physics simulation","compositing","DaVinci Resolve","Unreal Engine","virtual production","camera tracking"],
        "query_en": "computer graphics 3D Blender realistic rendering PBR animation virtual production CGI tutorial",
        "query_th": "กราฟิกคอมพิวเตอร์ 3D Blender เรนเดอร์สมจริง แอนิเมชัน วิดีโอเสมือนจริง",
    },
    "การพัฒนา Zyphere-ระบบเอเจนต์": {
        "sub_branches": ["สถาปัตยกรรมเอเจนต์", "ความจำและ RAG", "การประเมินและความปลอดภัย", "เครื่องมือและออโตเมชัน", "การเรียนรู้ด้วยตนเอง"],
        "concepts": ["agent architecture","tool use","RAG","memory","eval harness","safety guardrails","self improvement loop","world learning","local model"],
        "query_en": "autonomous AI agent architecture self improvement evaluation memory tool use open source",
        "query_th": "เอเจนต์ AI พัฒนาตัวเอง สถาปัตยกรรม ความจำ การประเมิน เครื่องมือ",
    },
}

EN_HINTS = {
    "ฟิสิกส์ควอนตัม": "quantum mechanics entanglement computing",
    "ฟิสิกส์คลาสสิก": "classical mechanics thermodynamics electromagnetism",
    "ดาราศาสตร์-จักรวาล": "astronomy cosmology astrophysics",
    "คณิตศาสตร์บริสุทธิ์": "abstract algebra analysis topology number theory",
    "คณิตศาสตร์ประยุกต์": "applied mathematics differential equations statistics",
    "ตรรกะและทฤษฎีข้อมูล": "logic information theory computation cryptography",
    "พันธุกรรม-ชีวโมเลกุล": "genetics molecular biology genomics CRISPR",
    "เซลล์และเนื้อเยื่อ": "cell biology histology cell signaling",
    "ภูมิคุ้มกัน-โรค": "immunology vaccines infectious disease",
    "สมอง-ประสาทวิทยา": "neuroscience brain memory plasticity",
    "สรีระและเภสัช": "physiology pharmacology drug safety",
    "การแพทย์คลินิก": "clinical medicine evidence based diagnosis",
    "จิตวิทยา": "psychology cognitive social clinical development",
    "ปัญญาประดิษฐ์": "artificial intelligence machine learning NLP ethics",
    "อัลกอริทึม-โครงสร้างข้อมูล": "algorithms data structures complexity",
    "วิศวกรรมซอฟต์แวร์": "software engineering architecture testing",
    "ความมั่นคงไซเบอร์": "cybersecurity cryptography network defense",
    "ฐานข้อมูล-ข้อมูลขนาดใหญ่": "databases big data distributed systems",
    "คอมพิวเตอร์วิทัศน์-เสียง": "computer vision speech audio processing",
    "หุ่นยนต์-ระบบอัตโนมัติ": "robotics automation control systems",
    "วิศวกรรมไฟฟ้า-อิเล็กทรอนิกส์": "electrical electronics circuits signal processing",
    "วิศวกรรมเครื่องกล": "mechanical engineering dynamics thermodynamics",
    "วิศวกรรมโยธา-โครงสร้าง": "civil engineering structures geotechnical",
    "วิศวกรรมเคมี-วัสดุ": "chemical engineering materials science",
    "สถาปัตยกรรม-การออกแบบ": "architecture urban design interaction design",
    "เศรษฐกิจมหภาค-การเงิน": "macroeconomics monetary policy finance",
    "การเงิน-การลงทุน": "investment portfolio corporate finance",
    "การบัญชี-ตรวจสอบ": "accounting auditing financial reporting",
    "การตลาด-ธุรกิจ": "marketing branding consumer behavior",
    "การจัดการ-ภาวะผู้นำ": "management leadership organizational behavior",
    "กฎหมาย-สิทธิมนุษยชน": "law human rights international law",
    "จริยธรรม-ปรัชญา": "philosophy ethics epistemology",
    "ประวัติศาสตร์-อารยธรรม": "history civilizations archaeology",
    "สังคมวิทยา-มานุษยวิทยา": "sociology anthropology culture",
    "รัฐศาสตร์-ความสัมพันธ์ระหว่างประเทศ": "political science international relations",
    "ภาษาศาสตร์-การแปล": "linguistics translation semantics",
    "วรรณกรรม-การเขียน": "literature writing rhetoric",
    "การสอน-การศึกษา": "education pedagogy learning sciences",
    "ดนตรี-เสียง": "music theory acoustics audio",
    "ภาพยนตร์-สื่อ-กราฟฟิก": "film media graphic design visual communication",
    "ภูมิอากาศ-สิ่งแวดล้อม": "climate change environmental science",
    "เกษตร-อาหาร": "agriculture food science sustainable farming",
    "น้ำ-ทรัพยากร": "water resources hydrology sustainability",
    "พลังงาน-นิวเคลียร์": "energy systems nuclear engineering renewables",
    "อวกาศ-การสำรวจ": "space exploration planetary science aerospace",
    "การเอาชีวิตรอด-ความปลอดภัย": "safety engineering disaster resilience first aid",
}


def _concepts(faculty):
    out = []
    for sub, terms in (TREE.get(faculty) or {}).items():
        for t in terms:
            if t and t not in out:
                out.append(t)
    return out


def build_map():
    """Return all learnable world domains with concrete public-source queries."""
    rows = []
    for fac, subs in list(TREE.items()) + [(k, {s:[] for s in v["sub_branches"]}) for k,v in EXTRA_DOMAINS.items()]:
        concepts = _concepts(fac) if fac in TREE else list((EXTRA_DOMAINS.get(fac) or {}).get("concepts") or [])
        en = EN_HINTS.get(fac) or (EXTRA_DOMAINS.get(fac) or {}).get("query_en") or " ".join(concepts[:4])
        th = (EXTRA_DOMAINS.get(fac) or {}).get("query_th") or fac.replace("-", " ")
        rows.append({
            "faculty": fac,
            "sub_branches": list(subs.keys()),
            "sub_branch_count": len(subs),
            "concepts": concepts,
            "concept_count": len(concepts),
            "query_en": en,
            "query_th": th,
            "sources": [
                {"kind": "wikipedia", "url": "https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch=" + quote(en[:90]) + "&format=json&srlimit=2"},
                {"kind": "openalex", "url": "https://api.openalex.org/works?search=" + quote(en[:90]) + "&per-page=2"},
                {"kind": "news_rss", "url": "https://news.google.com/rss/search?q=" + quote(en[:80]) + "&hl=en-US&gl=US&ceid=US:en"},
                {"kind": "news_rss_th", "url": "https://news.google.com/rss/search?q=" + quote(th) + "&hl=th&gl=TH&ceid=TH:th"},
            ],
        })
    return {"ok": True, "faculties": len(rows),
            "sub_branches": sum(r["sub_branch_count"] for r in rows),
            "concepts": sum(r["concept_count"] for r in rows),
            "rows": rows,
            "note": "แผนที่หมวดความรู้ทั่วโลกที่ระบบสามารถเรียนรู้/ฝึกสมองในบ้านได้จริง "
                    "(ไม่ได้อ้างว่าเชี่ยวชาญทุกแขนง)"}


def coverage(knowledge_items, world_state=None):
    """Measure learned vs empty domains from real stored knowledge."""
    counts = {fac: 0 for fac in list(TREE.keys()) + list(EXTRA_DOMAINS.keys())}
    for it in (knowledge_items or []):
        if not isinstance(it, dict):
            continue
        cat = str(it.get("category") or "")
        if cat in counts:
            counts[cat] += 1
    gaps = [k for k, v in counts.items() if v == 0]
    return {
        "ok": True,
        "faculties": len(counts),
        "learned_faculties": len(counts) - len(gaps),
        "gap_faculties": len(gaps),
        "counts": counts,
        "gaps": gaps,
        "total_items": sum(counts.values()),
        "last_world_run": (world_state or {}).get("last_run") if isinstance(world_state, dict) else None,
    }


def priority_faculties(cov, n=3):
    """Round-robin priority: least-learned domains first (even growth across the map)."""
    counts = cov.get("counts") or {}
    keys = list(TREE.keys()) + list(EXTRA_DOMAINS.keys())
    ranked = sorted(keys, key=lambda k: (counts.get(k, 0), k))
    return ranked[:max(1, min(int(n or 3), len(ranked)))]


if __name__ == "__main__":
    m = build_map()
    print(json.dumps({k: v for k, v in m.items() if k != "rows"}, ensure_ascii=False))
