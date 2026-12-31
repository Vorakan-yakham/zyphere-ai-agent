"""Zyphere Tech Radar - verifiable "learn what's new -> propose upgrades" loop.

This does NOT auto-edit/deploy code. It collects recent tech/news evidence from
public sources (RSS/web/wiki via ExternalKnowledge), dedupes it, stores a local
radar log, and creates proposal queue items for human review/deploy.
"""
from __future__ import annotations
import os, json, time, threading, hashlib, re

def _now(): return int(time.time())
def _clip(s,n=400): return re.sub(r"\s+"," ", str(s or "")).strip()[:n]

class TechRadar:
    def __init__(self, base_dir, knowledge=None, self_brain=None):
        self.base_dir = base_dir
        self.knowledge = knowledge
        self.self_brain = self_brain
        self.data_dir = os.path.join(base_dir, "data", "tech_radar")
        self.log_path = os.path.join(self.data_dir, "radar.json")
        self.queue_path = os.path.join(self.data_dir, "proposals.json")
        self.lock = threading.RLock()
        os.makedirs(self.data_dir, exist_ok=True)
        self.state = self._read(self.log_path, {"ok":True,"runs":[],"seen":{}})
        self.queue = self._read(self.queue_path, {"ok":True,"items":[]})

    def _read(self, path, default):
        try:
            with open(path, "r", encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else default
        except Exception:
            return dict(default)

    def _write(self, path, data):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)

    def _save(self):
        self._write(self.log_path, self.state)
        self._write(self.queue_path, self.queue)

    def _key(self, title, url=""):
        base = (url.strip().lower() or title.strip().lower())
        return hashlib.sha1(base.encode("utf-8", errors="ignore")).hexdigest()[:16]

    def _sources(self, limit=8):
        items = []
        # RSS public feeds (no key), fetched in parallel with a short timeout
        try:
            import requests, xml.etree.ElementTree as ET
            from concurrent.futures import ThreadPoolExecutor
            headers = {"User-Agent": "ZyphereTechRadar/1.0"}
            feeds = [
                ("rss_google_ai", "https://news.google.com/rss/search?q=AI+agent+technology+when:7d&hl=en-US&gl=US&ceid=US:en"),
                ("rss_google_th", "https://news.google.com/rss/search?q=%E0%B9%80%E0%B8%97%E0%B8%84%E0%B9%82%E0%B8%99%E0%B9%82%E0%B8%A5%E0%B8%A2%E0%B8%B5+AI+when:7d&hl=th&gl=TH&ceid=TH:th"),
                ("rss_hn", "https://hnrss.org/frontpage"),
            ]
            def _fetch(pair):
                source, fu = pair
                try:
                    rr = requests.get(fu, headers=headers, timeout=6)
                    if not rr.ok or not rr.content:
                        return []
                    root = ET.fromstring(rr.content)
                    nodes = root.findall('.//item')
                    if not nodes:
                        ns = {'a':'http://www.w3.org/2005/Atom'}
                        nodes = root.findall('.//a:entry', ns)
                    out = []
                    for it in nodes[: max(2, limit//2)]:
                        title = _clip(it.findtext('title') or it.findtext('{http://www.w3.org/2005/Atom}title') or '', 220)
                        link = _clip(it.findtext('link') or '', 600)
                        if not link:
                            lnode = it.find('{http://www.w3.org/2005/Atom}link')
                            if lnode is not None:
                                link = _clip(lnode.attrib.get('href') or '', 600)
                        pub = _clip(it.findtext('pubDate') or it.findtext('{http://www.w3.org/2005/Atom}updated') or '', 80)
                        if title:
                            out.append({"title": title, "url": link, "published": pub, "source": source, "snippet": ""})
                    return out
                except Exception:
                    return []
            with ThreadPoolExecutor(max_workers=3) as ex:
                for part in ex.map(_fetch, feeds):
                    items.extend(part)
        except Exception:
            pass
        # Wikipedia/web fallback only if RSS produced too little (keeps UI fast)
        if len(items) < 3 and self.knowledge and hasattr(self.knowledge, "search_all"):
            for q in ["latest AI agent technology updates"]:
                try:
                    res = self.knowledge.search_all(q, n=3, sources=["wikipedia"])
                    for it in ((res or {}).get("results") or [])[:3]:
                        title = _clip(it.get("title") or it.get("text") or it.get("snippet") or q, 220)
                        url = _clip(it.get("url") or "", 600)
                        snip = _clip(it.get("snippet") or it.get("text") or "", 500)
                        src = _clip(it.get("source") or "web_search", 40)
                        if title:
                            items.append({"title": title, "url": url, "published": _clip(it.get("published") or it.get("date") or "", 80), "source": src, "snippet": snip})
                except Exception:
                    continue
        # dedupe
        out=[]; seen=set()
        for it in items:
            k=self._key(it.get("title",""), it.get("url",""))
            if not k or k in seen: continue
            seen.add(k); it["id"]=k; out.append(it)
        return out[:max(3,min(20,int(limit or 8)))]

    def _proposal_for(self, item):
        title = item.get("title") or "tech update"
        url = item.get("url") or ""
        src = item.get("source") or "unknown"
        # Simple safe heuristic proposal (no code changes). Honest and reviewable.
        return {
            "id": "tr_" + (item.get("id") or self._key(title,url)),
            "created_at": _now(),
            "status": "pending_review",   # requires human review/deploy
            "priority": "medium",
            "topic": _clip(title, 220),
            "why": "พบการเปลี่ยนแปลง/แนวโน้มใหม่จากแหล่งสาธารณะ ที่อาจเกี่ยวข้องกับ Zyphere",
            "evidence": [{"title": _clip(title,220), "url": url, "source": src, "published": item.get("published") or "", "snippet": _clip(item.get("snippet") or "", 300)}],
            "proposed_actions": [
                "อัปเดตเอกสาร/ความรู้ของ Zyphere ให้ตรงกับข้อมูลใหม่ (แผนก/แหล่งข้อมูล/ตัวอย่าง)",
                "ปรับ prompt/policy และเพิ่ม provenance ให้ชัดเจนขึ้น",
                "เพิ่ม safety/eval case ที่สอดคล้องกับประเด็นใหม่",
                "พิจารณา provider/model ผ่าน env vars (ไม่ฝังคีย์ในโค้ด)",
            ],
            "acceptance_checks": [
                "ตรวจสอบ URL/วันที่ของหลักฐาน",
                "ทดสอบซ้ำได้และไม่ก่อให้เกิดผลข้างเคียง",
                "รัน py_compile/eval และตรวจว่าไม่มี secret รั่ว",
            ],
            "auto_apply": False,
        }

    def status(self):
        with self.lock:
            runs = self.state.get("runs") or []
            items = self.queue.get("items") or []
            pending = [x for x in items if x.get("status") == "pending_review"]
            return {"ok": True, "runs": len(runs), "pending_proposals": len(pending), "total_proposals": len(items),
                    "last_run": runs[-1] if runs else None, "data_dir": self.data_dir}

    def list_proposals(self, limit=20, status=None):
        with self.lock:
            items = list(self.queue.get("items") or [])
            if status:
                items = [x for x in items if x.get("status")==status]
            items = list(reversed(items))[:max(1,min(100,int(limit or 20)))]
            return {"ok": True, "items": items, "total": len(self.queue.get("items") or [])}

    def run(self, limit=8):
        with self.lock:
            found = self._sources(limit=limit)
            seen = self.state.setdefault("seen", {})
            new_items=[]; proposals=[]
            for it in found:
                k = it.get("id") or self._key(it.get("title",""), it.get("url",""))
                if k in seen:
                    continue
                seen[k] = {"t": _now(), "title": _clip(it.get("title"),160), "url": it.get("url",""), "source": it.get("source","")}
                new_items.append(it)
                p = self._proposal_for(it)
                # avoid duplicate proposal ids
                existing = {x.get("id") for x in (self.queue.get("items") or [])}
                if p["id"] not in existing:
                    self.queue.setdefault("items", []).append(p)
                    proposals.append(p)
            run = {"t": _now(), "found": len(found), "new": len(new_items), "proposals_created": len(proposals),
                   "sources": sorted(list({i.get("source") for i in found if i.get("source")})),
                   "sample": [{"title": i.get("title"), "url": i.get("url"), "source": i.get("source")} for i in found[:5]]}
            self.state.setdefault("runs", []).append(run)
            # cap
            self.state["runs"] = (self.state.get("runs") or [])[-200:]
            # cap seen map (simple)
            if len(seen) > 2000:
                for k in list(seen.keys())[:500]:
                    seen.pop(k, None)
            self.queue["items"] = (self.queue.get("items") or [])[-500:]
            self._save()
            # record verifiable memory
            try:
                if self.self_brain and (new_items or proposals):
                    self.self_brain.remember_experience(
                        kind="tech_radar",
                        title=f"Tech radar run ({len(new_items)} new)",
                        lesson=_clip("; ".join([i.get("title","") for i in new_items[:5]]) or "no new items", 1000),
                        outcome="new_items_found" if new_items else "no_new_items",
                        source="tech_radar",
                        evidence=[i.get("url") for i in new_items[:5] if i.get("url")],
                        confidence=0.6 if new_items else 0.4,
                        meta={"found": len(found), "new": len(new_items), "proposals_created": len(proposals)}
                    )
            except Exception:
                pass
            return {"ok": True, "run": run, "new_items": new_items[:10], "proposals_created": proposals[:10], "status": self.status()}
