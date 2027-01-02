"""Zyphere World Learning - automatic, in-house self-learning from public sources.

No external LLM required. It harvests public information (RSS/Atom, Wikipedia,
OpenAlex, and existing web search providers when configured), stores evidence in
local memory/knowledge, and creates improvement proposals for review.

Safety: read-only public fetches, no secret exfiltration, no auto code deploy.
"""
from __future__ import annotations
import os, json, time, threading, hashlib, re
import requests

UA = "ZyphereWorldLearning/1.0 (+https://github.com/Vorakan-yakham/zyphere-ai-agent)"

def _now(): return int(time.time())
def _clip(s,n=500): return re.sub(r"\s+"," ", str(s or "")).strip()[:n]

class WorldLearner:
    def __init__(self, base_dir, brain=None, self_brain=None, knowledge=None, ext_knowledge=None, tech_radar=None, eval_harness=None, knowledge_add_fn=None):
        self.base_dir = base_dir
        self.brain = brain
        self.self_brain = self_brain
        self.knowledge = knowledge
        self.ext_knowledge = ext_knowledge
        self.tech_radar = tech_radar
        self.eval_harness = eval_harness
        self.knowledge_add_fn = knowledge_add_fn
        self.data_dir = os.path.join(base_dir, "data", "world_learning")
        os.makedirs(self.data_dir, exist_ok=True)
        self.state_path = os.path.join(self.data_dir, "state.json")
        self.lock = threading.RLock()
        self.state = self._load()
        self.running = False
        self._stop = threading.Event()
        self._thread = None
        self.interval = max(300, int(os.environ.get("WORLD_LEARN_INTERVAL_SEC", "1800") or 1800))
        self.enabled = str(os.environ.get("WORLD_LEARNING", "1")).strip().lower() not in ("0","false","off","no")

    def _load(self):
        try:
            with open(self.state_path, "r", encoding="utf-8") as f:
                d=json.load(f); return d if isinstance(d,dict) else {}
        except Exception:
            return {"ok":True,"runs":0,"last_run":None,"seen":{},"last_items":[],"last_error":None}

    def _save(self):
        tmp=self.state_path+".tmp"
        with open(tmp,"w",encoding="utf-8") as f: json.dump(self.state,f,ensure_ascii=False,indent=2)
        os.replace(tmp,self.state_path)

    def _key(self, title, url=""):
        base=(str(url or "").strip().lower() or str(title or "").strip().lower())
        return hashlib.sha1(base.encode("utf-8",errors="ignore")).hexdigest()[:16] if base else ""

    def _add_seen(self, k, item):
        seen=self.state.setdefault("seen",{})
        seen[k]={"t":_now(),"title":_clip(item.get("title"),160),"url":_clip(item.get("url"),400)}
        # keep bounded
        if len(seen)>2000:
            for kk in list(seen.keys())[:800]: seen.pop(kk,None)

    def _fetch_rss(self, url, source, limit=6):
        out=[]
        try:
            import xml.etree.ElementTree as ET
            r=requests.get(url, headers={"User-Agent":UA}, timeout=12)
            if not r.ok or not r.content: return out
            root=ET.fromstring(r.content)
            nodes=root.findall('.//item')
            if not nodes:
                ns={'a':'http://www.w3.org/2005/Atom'}
                nodes=root.findall('.//a:entry', ns)
            for it in nodes[:limit]:
                title=_clip(it.findtext('title') or it.findtext('{http://www.w3.org/2005/Atom}title') or '',220)
                link=_clip(it.findtext('link') or '',600)
                if not link:
                    lnode=it.find('{http://www.w3.org/2005/Atom}link')
                    if lnode is not None: link=_clip(lnode.attrib.get('href') or '',600)
                desc=_clip(it.findtext('description') or it.findtext('{http://www.w3.org/2005/Atom}summary') or '',500)
                if title:
                    out.append({"title":title,"url":link,"snippet":desc,"source":source})
        except Exception:
            return out
        return out

    def _fetch_wikipedia(self, limit=4):
        out=[]
        headers={"User-Agent":UA, "Accept-Language":"th,en;q=0.8"}
        try:
            r=requests.get("https://en.wikipedia.org/api/rest_v1/page/random/summary", headers=headers, timeout=10)
            if r.ok:
                j=r.json(); title=_clip(j.get("title"),200); extract=_clip(j.get("extract"),700); url=_clip((j.get("content_urls") or {}).get("desktop",{}).get("page") or j.get("canonicalurl"),500)
                if title: out.append({"title":title,"url":url,"snippet":extract,"source":"wikipedia_random"})
        except Exception: pass
        try:
            nowg=time.gmtime(); url="https://en.wikipedia.org/api/rest_v1/feed/featured/%04d/%02d/%02d" % (nowg.tm_year, nowg.tm_mon, nowg.tm_mday)
            r=requests.get(url, headers=headers, timeout=10)
            if r.ok:
                j=r.json() or {}
                for item in ((j.get("mostread") or {}).get("articles") or [])[:limit]:
                    title=_clip(item.get("title") or item.get("displaytitle"),200)
                    extract=_clip(item.get("extract") or item.get("description"),700)
                    u=_clip(((item.get("content_urls") or {}).get("desktop") or {}).get("page"),500)
                    if title: out.append({"title":title,"url":u,"snippet":extract,"source":"wikipedia_trending"})
        except Exception: pass
        return out[:limit+1]

    def _fetch_openalex(self, query, limit=3):
        out=[]
        try:
            r=requests.get("https://api.openalex.org/works", params={"search":query,"per-page":limit,"sort":"from_publication_date:desc"},
                           headers={"User-Agent":UA}, timeout=12)
            if not r.ok: return out
            for w in ((r.json() or {}).get("results") or [])[:limit]:
                title=_clip(w.get("display_name") or w.get("title"),220)
                url=_clip(w.get("id") or ((w.get("primary_location") or {}).get("landing_page_url") or ""),500)
                date=_clip(w.get("publication_date") or w.get("publication_year"),40)
                snippet=_clip(f"งานวิจัย/บทความ ({date}) {title}", 400)
                if title: out.append({"title":title,"url":url,"snippet":snippet,"source":"openalex"})
        except Exception:
            return out
        return out

    def _wikipedia_search(self, query, faculty, limit=2):
        """Fetch real Wikipedia search hits + extracts for a world-knowledge domain."""
        out=[]
        try:
            headers={"User-Agent":UA, "Accept-Language":"th,en;q=0.8"}
            r=requests.get("https://en.wikipedia.org/w/api.php",
                           params={"action":"query","list":"search","srsearch":query[:120],"format":"json","srlimit":limit},
                           headers=headers, timeout=10)
            if not r.ok: return out
            titles=[x.get("title") for x in ((r.json() or {}).get("query") or {}).get("search") or [] if x.get("title")]
            for t in titles[:limit]:
                sr=requests.get("https://en.wikipedia.org/api/rest_v1/page/summary/" + requests.utils.quote(t.replace(" ","_")),
                                headers=headers, timeout=10)
                if sr.ok:
                    j=sr.json() or {}
                    title=_clip(j.get("title") or t,220)
                    extract=_clip(j.get("extract"),900)
                    url=_clip((j.get("content_urls") or {}).get("desktop",{}).get("page") or j.get("canonicalurl"),500)
                    if title and extract:
                        out.append({"title":title,"url":url,"snippet":extract,"source":"wikipedia_domain","faculty":faculty})
        except Exception:
            return out
        return out

    def _faculty_harvest(self, faculty, limit=4):
        """Harvest verifiable public evidence for one world-knowledge faculty."""
        out=[]
        try:
            import world_knowledge_map as _WKM
            row=next((r for r in (_WKM.build_map().get("rows") or []) if r.get("faculty")==faculty), None)
        except Exception:
            row=None
        if not row:
            return out
        qen=str(row.get("query_en") or faculty)
        qth=str(row.get("query_th") or faculty)
        # For practical graphics/video domains, also collect direct reference pages.
        if faculty == "กราฟิกคอมพิวเตอร์-3D-วีดีโอเสมือนจริง":
            out.extend(self._wikipedia_search("Blender 3D computer graphics rendering", faculty, limit=2))
            out.extend(self._wikipedia_search("Physically based rendering computer graphics", faculty, limit=1))
        out.extend(self._wikipedia_search(qen, faculty, limit=2))
        for it in self._fetch_openalex(qen, limit=2):
            it["faculty"]=faculty; out.append(it)
        for src,url in [
            ("domain_news_en", "https://news.google.com/rss/search?q=" + requests.utils.quote(qen[:80]) + "&hl=en-US&gl=US&ceid=US:en"),
            ("domain_news_th", "https://news.google.com/rss/search?q=" + requests.utils.quote(qth) + "&hl=th&gl=TH&ceid=TH:th"),
        ]:
            for it in self._fetch_rss(url, src, limit=2):
                it["faculty"]=faculty; out.append(it)
        return out[:max(3,min(12,int(limit or 6)))]

    def harvest(self, limit=12, category=None):
        items=[]
        feeds=[
            ("rss_google_ai","https://news.google.com/rss/search?q=AI+agent+technology+when:7d&hl=en-US&gl=US&ceid=US:en"),
            ("rss_google_th","https://news.google.com/rss/search?q=%E0%B9%80%E0%B8%97%E0%B8%84%E0%B9%82%E0%B8%99%E0%B9%82%E0%B8%A5%E0%B8%A2%E0%B8%B5+AI+when:7d&hl=th&gl=TH&ceid=TH:th"),
            ("rss_hn","https://hnrss.org/frontpage"),
            ("rss_arxiv_ai","https://rss.arxiv.org/rss/cs.AI"),
        ]
        for src,url in feeds:
            items.extend(self._fetch_rss(url,src,limit=4))
        items.extend(self._fetch_wikipedia(limit=4))
        items.extend(self._fetch_openalex("autonomous AI agent self improving", limit=3))
        # World-knowledge rotation: cover all 46 learnable domains evenly over rounds.
        focus = category
        if not focus:
            try:
                import world_knowledge_map as _WKM
                knowledge_items=[]
                try:
                    kn=os.path.join(self.base_dir,"data","knowledge.json")
                    if os.path.exists(kn):
                        knowledge_items=(json.load(open(kn,encoding="utf-8")) or {}).get("items") or []
                except Exception:
                    pass
                cov=_WKM.coverage(knowledge_items, self.state)
                focus=_WKM.priority_faculties(cov, 1)[0]
            except Exception:
                focus=None
        if focus:
            items.extend(self._faculty_harvest(focus, limit=max(4, min(8, int(limit or 12) // 2))))
        # optional configured web search
        try:
            if self.ext_knowledge and hasattr(self.ext_knowledge, "search_web"):
                sr=self.ext_knowledge.search_web("latest autonomous AI agent tools 2026", n=3)
                for it in ((sr or {}).get("results") or [])[:3]:
                    items.append({"title":_clip(it.get("title"),220),"url":_clip(it.get("url") or it.get("link"),500),"snippet":_clip(it.get("snippet"),500),"source":"web_search"})
        except Exception:
            pass
        # dedupe
        out=[]; seen=set()
        for it in items:
            k=self._key(it.get("title"), it.get("url"))
            if not k or k in seen: continue
            seen.add(k); it["id"]=k; out.append(it)
        return out[:max(3,min(30,int(limit or 12)))]

    def learn_items(self, items):
        learned=0
        for it in items:
            title=_clip(it.get("title"),220); snip=_clip(it.get("snippet"),700); url=_clip(it.get("url"),500); src=_clip(it.get("source"),60)
            if not title: continue
            # local symbolic brain
            try:
                if self.brain and hasattr(self.brain,'learn_text'):
                    self.brain.learn_text(f"{title}. {snip} source:{url}", source=f"world:{src}")
            except Exception: pass
            # knowledge store
            try:
                if callable(self.knowledge_add_fn):
                    dom=str(it.get("faculty") or it.get("category") or "")
                    cat = dom if dom else ("research_science" if src=="openalex" else ("world_news" if src.startswith("rss_") or "wikipedia" in src else "ai_technology"))
                    self.knowledge_add_fn({"topic":title,"summary":snip,"source":src,"url":url,"t":_now(),"kind":"world_learning","category":cat,"evidence":[{"title":title,"url":url,"source":src,"snippet":snip[:280]}]})
                elif self.knowledge and hasattr(self.knowledge,'remember'):
                    self.knowledge.remember(kind='world_learning', title=title, content=snip, source=url or src, meta={'source':src,'url':url,'t':_now()})
                elif self.knowledge and hasattr(self.knowledge,'add'):
                    self.knowledge.add({"topic":title,"summary":snip,"source":src,"url":url,"t":_now(),"kind":"world_learning"})
            except Exception: pass
            # self brain
            try:
                if self.self_brain and hasattr(self.self_brain,'remember_experience'):
                    self.self_brain.remember_experience(kind='world_learning', title=title, detail=snip, outcome={'url':url,'source':src}, source=src, verified=bool(url))
            except Exception: pass
            learned+=1
        return learned

    def run_once(self, limit=12, category=None):
        with self.lock:
            try:
                items=self.harvest(limit=limit, category=category)
                self.state['last_category']=category
                fresh=[]
                seen=self.state.setdefault("seen",{})
                for it in items:
                    k=it.get('id') or self._key(it.get('title'),it.get('url'))
                    if not k or k in seen: continue
                    fresh.append(it)
                learned=self.learn_items(fresh[:limit])
                # tech radar proposals (safe, review-only)
                radar=None
                try:
                    if self.tech_radar and hasattr(self.tech_radar,'run'):
                        radar=self.tech_radar.run(limit=6)
                except Exception as e:
                    radar={"ok":False,"error":str(e)[:160]}
                # lightweight self-eval signal (no external calls) if available
                eval_result=None
                try:
                    if self.eval_harness and hasattr(self.eval_harness,'run'):
                        # run small? EvalHarness.run() is full but local/fast enough in this project; keep optional
                        pass
                except Exception:
                    eval_result=None
                for it in fresh[:limit]: self._add_seen(it.get('id'), it)
                self.state['runs']=int(self.state.get('runs') or 0)+1
                self.state['last_run']=_now()
                self.state['last_items']=[{"title":i.get('title'),"url":i.get('url'),"source":i.get('source')} for i in fresh[:10]]
                self.state['last_learned']=learned
                self.state['last_error']=None
                self.state['last_radar']={'ok': (radar or {}).get('ok') if isinstance(radar,dict) else None,
                                          'new_count': (radar or {}).get('new_count') if isinstance(radar,dict) else None}
                self._save()
                return {"ok":True,"found":len(items),"new":len(fresh),"learned":learned,"radar":self.state.get('last_radar'),"items":self.state['last_items']}
            except Exception as e:
                self.state['last_error']=str(e)[:300]; self.state['last_run']=_now(); self._save()
                return {"ok":False,"error":str(e)[:300]}

    def status(self):
        cov=None
        try:
            import world_knowledge_map as _WKM
            kn=os.path.join(self.base_dir,"data","knowledge.json")
            kitems=(json.load(open(kn,encoding="utf-8")) or {}).get("items") or [] if os.path.exists(kn) else []
            c=_WKM.coverage(kitems, self.state)
            cov={"faculties":c["faculties"],"learned_faculties":c["learned_faculties"],
                 "gap_faculties":c["gap_faculties"],"total_items":c["total_items"],
                 "priority":_WKM.priority_faculties(c,3)}
        except Exception:
            pass
        return {"ok":True,"enabled":self.enabled,"running":self.running,"interval_sec":self.interval,
                "runs":int(self.state.get('runs') or 0),"last_run":self.state.get('last_run'),
                "last_learned":self.state.get('last_learned'),"last_error":self.state.get('last_error'),
                "last_category":self.state.get('last_category'),
                "last_items":(self.state.get('last_items') or [])[-5:],
                "last_radar":self.state.get('last_radar'),"coverage":cov,"data_dir":self.data_dir}

    def start(self):
        if not self.enabled: return {"ok":False,"error":"disabled"}
        if self.running and self._thread and self._thread.is_alive(): return {"ok":True,"already":True}
        self._stop.clear(); self.running=True
        self._thread=threading.Thread(target=self._loop, daemon=True, name="world-learner")
        self._thread.start(); return {"ok":True,"started":True}

    def stop(self):
        self._stop.set(); self.running=False; return {"ok":True}

    def _loop(self):
        # initial small delay to not block boot
        for _ in range(15):
            if self._stop.is_set(): return
            time.sleep(1)
        while not self._stop.is_set():
            try: self.run_once(limit=10)
            except Exception: pass
            for _ in range(max(30,self.interval)):
                if self._stop.is_set(): return
                time.sleep(1)
