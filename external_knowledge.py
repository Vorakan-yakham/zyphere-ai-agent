"""Zyphere External Knowledge Hub.

Unified access layer for:
  1. real-time web search (Serper / Google CSE when configured, DuckDuckGo
     instant answers otherwise, plus the app's existing ``search_web``)
  2. open academic databases (OpenAlex / Crossref, or the project's
     ``ResearchLibrary`` when available)
  3. Wikipedia open API
  4. the project's persistent knowledge base (``data/knowledge.json``) and
     Markdown/text files inside the repository

All credentials are read from environment variables only:
  SERPER_API_KEY, GOOGLE_SEARCH_API_KEY, GOOGLE_CSE_ID.
No token/secret is stored in code or written to disk by this module.
"""
from __future__ import annotations

import html
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

UA = "ZyphereKnowledgeHub/1.0 (+https://github.com/Vorakan-yakham/zyphere-ai-agent)"
_TOKEN_RE = re.compile(r"[A-Za-z0-9\u0E00-\u0E7F]{2,}", re.UNICODE)
_SKIP_DIRS = {".git", "__pycache__", "node_modules", "libs", "media", "data", "venv", ".venv"}
_EXT = {".md", ".txt", ".py", ".json", ".rst"}
_RELIABILITY = {"A": 1.0, "B": 0.75, "C": 0.5, "D": 0.25}
_BLOCK = ("พนัน", "casino", "gambling", "บาคาร่า", "สล็อต", "ผิดกฎหมาย")


def _tokens(text):
    return [t.lower() for t in _TOKEN_RE.findall(str(text or ""))]


def _clip(text, limit=600):
    return " ".join(str(text or "").split())[:limit]


def _clean_html(raw, limit=12000):
    s = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer|header)[^>]*>.*?</\1>", " ", raw or "")
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    return _clip(html.unescape(s), limit)


class ExternalKnowledge:
    """Search + knowledge-base manager with an in-memory index/cache."""

    def __init__(self, data_dir=None, base_dir=None, items_fn=None, upsert_fn=None,
                 web_search_fn=None, research_fn=None, timeout=12):
        self.base_dir = base_dir or os.path.dirname(os.path.abspath(__file__))
        self.data_dir = data_dir or os.path.join(self.base_dir, "data")
        self.items_fn = items_fn
        self.upsert_fn = upsert_fn
        self.web_search_fn = web_search_fn
        self.research_fn = research_fn
        self.timeout = int(timeout or 12)
        self.serper_key = os.environ.get("SERPER_API_KEY", "").strip()
        self.google_key = os.environ.get("GOOGLE_SEARCH_API_KEY", "").strip()
        self.google_cse = os.environ.get("GOOGLE_CSE_ID", "").strip()
        self._cache = {}
        self._repo_docs = []
        self._repo_indexed_at = 0
        self._lock = threading.RLock()

    # --------------------------------------------------------------- status
    def status(self):
        return {
            "ok": True,
            "serper": bool(self.serper_key),
            "google_cse": bool(self.google_key and self.google_cse),
            "app_search": callable(self.web_search_fn),
            "academic": callable(self.research_fn) or True,  # OpenAlex/Crossref are keyless
            "knowledge_items": len(self._kb_items()),
            "repo_docs_indexed": len(self._repo_docs),
            "cache_entries": len(self._cache),
            "version": "external-knowledge-1.0",
        }

    # ------------------------------------------------------------ web search
    def search_web(self, query, n=5):
        q = _clip(query, 300)
        if not q or any(b in q.lower() for b in _BLOCK):
            return {"ok": False, "error": "empty or blocked query", "results": []}
        n = max(1, min(int(n or 5), 10))
        cache_key = ("web", q, n)
        cached = self._cache_get(cache_key)
        if cached:
            return cached

        errors = {}
        if self.serper_key:
            try:
                r = requests.post(
                    "https://google.serper.dev/search",
                    headers={"X-API-KEY": self.serper_key, "Content-Type": "application/json",
                             "User-Agent": UA},
                    json={"q": q, "num": n}, timeout=self.timeout)
                r.raise_for_status()
                out = []
                for it in (r.json().get("organic") or [])[:n]:
                    out.append({"title": _clip(it.get("title"), 180),
                                "url": _clip(it.get("link"), 300),
                                "snippet": _clip(it.get("snippet"), 500),
                                "source": "Serper/Google", "reliability": "B"})
                if out:
                    return self._cache_set(cache_key, {"ok": True, "source": "serper",
                                                       "results": out, "errors": errors})
            except Exception as e:
                errors["serper"] = _clip(e, 160)

        if self.google_key and self.google_cse:
            try:
                r = requests.get(
                    "https://www.googleapis.com/customsearch/v1",
                    params={"key": self.google_key, "cx": self.google_cse, "q": q, "num": n},
                    headers={"User-Agent": UA}, timeout=self.timeout)
                r.raise_for_status()
                out = []
                for it in (r.json().get("items") or [])[:n]:
                    out.append({"title": _clip(it.get("title"), 180),
                                "url": _clip(it.get("link"), 300),
                                "snippet": _clip(it.get("snippet"), 500),
                                "source": "Google CSE", "reliability": "B"})
                if out:
                    return self._cache_set(cache_key, {"ok": True, "source": "google_cse",
                                                       "results": out, "errors": errors})
            except Exception as e:
                errors["google_cse"] = _clip(e, 160)

        if callable(self.web_search_fn):
            try:
                res = self.web_search_fn(q, n)
                items = res.get("results") or [] if isinstance(res, dict) else []
                out = [self._normalise(x, "app_search", "C") for x in items[:n]]
                if out:
                    return self._cache_set(cache_key, {"ok": True, "source": "app_search",
                                                       "results": out, "errors": errors})
            except Exception as e:
                errors["app_search"] = _clip(e, 160)

        # Keyless fallback: DuckDuckGo Instant Answer API.
        try:
            r = requests.get("https://api.duckduckgo.com/",
                             params={"q": q, "format": "json", "no_html": 1,
                                     "no_redirect": 1, "skip_disambig": 1},
                             headers={"User-Agent": UA}, timeout=self.timeout)
            r.raise_for_status()
            j = r.json() or {}
            out = []
            if j.get("AbstractText"):
                out.append({"title": _clip(j.get("Heading") or q, 180),
                            "url": _clip(j.get("AbstractURL"), 300),
                            "snippet": _clip(j.get("AbstractText"), 500),
                            "source": j.get("AbstractSource") or "DuckDuckGo",
                            "reliability": "C"})
            for t in (j.get("RelatedTopics") or [])[:n]:
                if isinstance(t, dict) and t.get("Text"):
                    out.append({"title": _clip(t.get("Text"), 140),
                                "url": _clip(t.get("FirstURL"), 300),
                                "snippet": _clip(t.get("Text"), 400),
                                "source": "DuckDuckGo", "reliability": "C"})
            if out:
                return self._cache_set(cache_key, {"ok": True, "source": "duckduckgo",
                                                   "results": out[:n], "errors": errors})
        except Exception as e:
            errors["duckduckgo"] = _clip(e, 160)

        return {"ok": False, "error": "web search unavailable", "results": [], "errors": errors}

    # -------------------------------------------------------- academic / DBs
    def search_academic(self, query, n=5):
        q = _clip(query, 300)
        if not q or any(b in q.lower() for b in _BLOCK):
            return {"ok": False, "error": "empty or blocked query", "results": []}
        n = max(1, min(int(n or 5), 10))
        cache_key = ("academic", q, n)
        cached = self._cache_get(cache_key)
        if cached:
            return cached

        results, errors = [], {}
        if callable(self.research_fn):
            try:
                res, err = self.research_fn(q, n)
                for x in (res or []):
                    results.append(self._normalise(x, x.get("source") or "research",
                                                   x.get("reliability") or "A"))
                if err:
                    errors["research"] = _clip(err, 160)
            except Exception as e:
                errors["research"] = _clip(e, 160)

        # Keyless open databases (only used when the local library is empty).
        if len(results) < n:
            for name, url, params, parser in (
                ("OpenAlex", "https://api.openalex.org/works", {"search": q, "per-page": n}, self._parse_openalex),
                ("Crossref", "https://api.crossref.org/works", {"query": q, "rows": n}, self._parse_crossref),
            ):
                try:
                    r = requests.get(url, params=params, headers={"User-Agent": UA},
                                     timeout=self.timeout)
                    r.raise_for_status()
                    for x in parser(r.json(), n):
                        results.append(x)
                except Exception as e:
                    errors[name.lower()] = _clip(e, 160)

        results = self._dedupe(results)[:n]
        if not results:
            return {"ok": False, "error": "academic search unavailable", "results": [], "errors": errors}
        return self._cache_set(cache_key, {"ok": True, "source": "open_databases",
                                           "results": results, "errors": errors})

    def _parse_openalex(self, data, n):
        out = []
        for it in (data.get("results") or [])[:n]:
            inv = it.get("abstract_inverted_index") or {}
            abstract = " ".join(list(inv.keys())[:50]) if inv else ""
            out.append({"title": _clip(it.get("title") or it.get("display_name"), 200),
                        "url": _clip(it.get("doi") or it.get("id"), 300),
                        "snippet": _clip(abstract or it.get("display_name"), 600),
                        "source": "OpenAlex", "reliability": "A",
                        "year": str(it.get("publication_year") or "")})
        return out

    def _parse_crossref(self, data, n):
        out = []
        for it in ((data.get("message") or {}).get("items") or [])[:n]:
            title = (it.get("title") or [""])[0]
            out.append({"title": _clip(title, 200),
                        "url": _clip(it.get("URL"), 300),
                        "snippet": _clip(" ".join(str(it.get("abstract") or "").split()) or title, 600),
                        "source": "Crossref", "reliability": "A",
                        "year": str(((it.get("published") or {}).get("date-parts") or [[""]])[0][0])})
        return out

    # -------------------------------------------------------------- wikipedia
    def search_wikipedia(self, query, n=3):
        q = _clip(query, 200)
        if not q:
            return {"ok": False, "error": "empty query", "results": []}
        try:
            r = requests.get("https://en.wikipedia.org/w/api.php",
                             params={"action": "query", "list": "search", "srsearch": q,
                                     "srlimit": max(1, min(int(n or 3), 5)), "format": "json"},
                             headers={"User-Agent": UA}, timeout=self.timeout)
            r.raise_for_status()
            out = []
            for it in (r.json().get("query") or {}).get("search") or []:
                out.append({"title": _clip(it.get("title"), 180),
                            "url": "https://en.wikipedia.org/wiki/" + requests.utils.quote(
                                str(it.get("title") or "").replace(" ", "_")),
                            "snippet": _clean_html(it.get("snippet"), 450),
                            "source": "Wikipedia", "reliability": "B"})
            return {"ok": True, "source": "wikipedia", "results": out}
        except Exception as e:
            return {"ok": False, "error": _clip(e, 160), "results": []}

    # -------------------------------------------------------------- all-in-one
    def search_all(self, query, n=5, sources=None):
        """Run selected sources in parallel and return ranked, deduped evidence."""
        q = _clip(query, 300)
        if not q:
            return {"ok": False, "error": "empty query", "results": []}
        sources = [str(x).strip().lower() for x in (sources or []) if str(x).strip()] or \
                  ["web", "academic", "wikipedia", "knowledge", "repo"]
        jobs = {
            "web": lambda: self.search_web(q, n),
            "academic": lambda: self.search_academic(q, n),
            "wikipedia": lambda: self.search_wikipedia(q, max(2, min(n, 3))),
            "knowledge": lambda: {"ok": True, "results": self.search_knowledge(q, n)["items"]},
            "repo": lambda: {"ok": True, "results": self.search_repo(q, n)["results"]},
        }
        raw, errors = {}, {}
        with ThreadPoolExecutor(max_workers=min(5, len(sources) or 1)) as ex:
            futs = {ex.submit(jobs[s]): s for s in sources if s in jobs}
            for f in as_completed(futs):
                name = futs[f]
                try:
                    raw[name] = f.result()
                    if raw[name].get("errors"):
                        errors[name] = raw[name]["errors"]
                except Exception as e:
                    errors[name] = _clip(e, 160)

        q_tokens = set(_tokens(q))
        merged = []
        for name, res in raw.items():
            for x in (res.get("results") or []):
                item = self._normalise(x, name, x.get("reliability") or "C")
                item["provider"] = name
                blob = set(_tokens(item.get("title") + " " + item.get("snippet")))
                item["rank"] = round(
                    _RELIABILITY.get(item.get("reliability", "C"), 0.4) * 4 +
                    len(blob & q_tokens) * 1.5 +
                    min(len(item.get("snippet") or ""), 500) / 400.0, 2)
                merged.append(item)
        merged = self._dedupe(merged)
        merged.sort(key=lambda x: -x["rank"])
        return {"ok": bool(merged), "query": q, "sources": sources, "results": merged[:max(1, n * 2)],
                "counts": {k: len((v.get("results") or [])) for k, v in raw.items()}, "errors": errors}

    # ---------------------------------------------------------- knowledge base
    def _kb_items(self):
        if callable(self.items_fn):
            try:
                return self.items_fn() or []
            except Exception:
                return []
        try:
            p = os.path.join(self.data_dir, "knowledge.json")
            with open(p, encoding="utf-8") as f:
                return (json.load(f) or {}).get("items") or []
        except Exception:
            return []

    def search_knowledge(self, query, limit=10):
        q = _clip(query, 300)
        limit = max(1, min(int(limit or 10), 50))
        items = self._kb_items()
        if not q:
            return {"query": q, "total": len(items), "items": items[:limit]}
        q_tok = set(_tokens(q))
        low = q.lower()
        scored = []
        for it in items:
            blob = " ".join(str(it.get(k) or "") for k in ("topic", "title", "summary", "source")) + \
                   " " + " ".join(str(x) for x in (it.get("points") or []) + (it.get("tags") or []))
            btok = set(_tokens(blob))
            score = (6 if low in blob.lower() else 0) + len(q_tok & btok) * 2
            if score > 0:
                scored.append((score, it))
        scored.sort(key=lambda x: -x[0])
        return {"query": q, "total": len(items),
                "items": [{**it, "score": s} for s, it in scored[:limit]]}

    def upsert_knowledge(self, topic, summary="", points=None, source="", tags=None, reliability=""):
        topic = _clip(topic, 160)
        if not topic or any(b in topic.lower() for b in _BLOCK):
            return {"ok": False, "error": "missing or blocked topic"}
        entry = {
            "topic": topic,
            "title": _clip(topic, 160),
            "summary": _clip(summary, 1200),
            "points": [_clip(x, 500) for x in (points or [])][:20],
            "source": _clip(source, 300),
            "sources": [_clip(source, 300)] if source else [],
            "tags": [_clip(x, 80) for x in (tags or [])][:12],
            "reliability": str(reliability or "C")[:1].upper(),
            "created_at": int(time.time()),
        }
        if callable(self.upsert_fn):
            try:
                saved = self.upsert_fn(entry)
                return {"ok": True, "entry": saved or entry, "mode": "app_callback"}
            except Exception as e:
                return {"ok": False, "error": _clip(e, 240)}

        # Direct-file fallback (standalone use).
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            p = os.path.join(self.data_dir, "knowledge.json")
            with self._lock:
                data = {"items": []}
                if os.path.exists(p):
                    with open(p, encoding="utf-8") as f:
                        data = json.load(f) or data
                items = data.get("items") or []
                norm = topic.casefold()
                for i, old in enumerate(items):
                    if str(old.get("topic") or "").casefold() == norm:
                        entry["id"] = old.get("id") or entry["created_at"]
                        entry["version"] = int(old.get("version") or 1) + 1
                        items[i] = entry
                        break
                else:
                    entry["id"] = str(entry["created_at"])
                    entry["version"] = 1
                    items.insert(0, entry)
                data["items"] = items[:500]
                data["updated_at"] = int(time.time())
                tmp = p + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                os.replace(tmp, p)
            return {"ok": True, "entry": entry, "mode": "direct_file"}
        except Exception as e:
            return {"ok": False, "error": _clip(e, 240)}

    # ------------------------------------------------------ repository corpus
    def ingest_repo(self, extensions=None, max_files=250):
        exts = set(extensions or _EXT)
        docs = []
        try:
            for root, dirs, files in os.walk(self.base_dir):
                dirs[:] = [d for d in dirs if d not in _SKIP_DIRS and not d.startswith(".")]
                for fn in files:
                    if len(docs) >= max_files:
                        break
                    if os.path.splitext(fn)[1].lower() not in exts:
                        continue
                    fp = os.path.join(root, fn)
                    try:
                        if os.path.getsize(fp) > 400_000:
                            continue
                        with open(fp, encoding="utf-8", errors="ignore") as f:
                            txt = f.read(60_000)
                        rel = os.path.relpath(fp, self.base_dir).replace("\\", "/")
                        for part in range(0, len(txt), 4000):
                            chunk = _clip(txt[part:part + 4000], 4000)
                            if len(_tokens(chunk)) >= 5:
                                docs.append({"path": rel, "text": chunk,
                                             "title": rel, "source": "repo", "reliability": "B"})
                    except Exception:
                        continue
        except Exception:
            pass
        with self._lock:
            self._repo_docs = docs
            self._repo_indexed_at = int(time.time())
        return {"ok": True, "files_indexed": len({d["path"] for d in docs}), "chunks": len(docs)}

    def search_repo(self, query, limit=5):
        q = _clip(query, 300)
        limit = max(1, min(int(limit or 5), 20))
        if not q:
            return {"query": q, "results": []}
        if not self._repo_docs:
            self.ingest_repo()
        q_tok = set(_tokens(q))
        low = q.lower()
        scored = []
        for d in self._repo_docs:
            toks = set(_tokens(d["text"]))
            score = len(q_tok & toks) * 2 + (3 if low in d["text"].lower() else 0)
            if score:
                scored.append((score, d))
        scored.sort(key=lambda x: -x[0])
        return {"query": q, "results": [{**d, "score": s,
                                         "snippet": _clip(d["text"], 500)} for s, d in scored[:limit]]}

    # ------------------------------------------------------------------ fetch
    def fetch(self, url, max_chars=12000):
        url = _clip(url, 1000)
        if not url.lower().startswith(("http://", "https://")):
            return {"ok": False, "error": "invalid url", "text": ""}
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=self.timeout,
                             allow_redirects=True)
            r.raise_for_status()
            title = ""
            m = re.search(r"(?is)<title[^>]*>(.*?)</title>", r.text or "")
            if m:
                title = _clip(html.unescape(m.group(1)), 200)
            return {"ok": True, "url": url, "title": title,
                    "text": _clean_html(r.text, max_chars)}
        except Exception as e:
            return {"ok": False, "error": _clip(e, 200), "url": url, "text": ""}

    # --------------------------------------------------------------- utilities
    def _cache_get(self, key):
        with self._lock:
            val = self._cache.get(key)
            if val and int(time.time()) - val[0] < 600:
                return val[1]
            return None

    def _cache_set(self, key, value):
        with self._lock:
            if len(self._cache) > 300:
                self._cache.clear()
            self._cache[key] = (int(time.time()), value)
        return value

    @staticmethod
    def _normalise(item, source="external", reliability="C"):
        if not isinstance(item, dict):
            return {"title": _clip(item, 160), "snippet": _clip(item, 500), "url": "",
                    "source": source, "reliability": reliability}
        text = item.get("snippet") or item.get("summary") or item.get("text") or \
               item.get("snippet_text") or item.get("abstract") or ""
        return {
            "title": _clip(item.get("title") or item.get("name") or item.get("topic"), 180),
            "url": _clip(item.get("url") or item.get("link") or item.get("doi"), 300),
            "snippet": _clip(text, 600),
            "source": _clip(item.get("source") or item.get("provider") or source, 80),
            "reliability": str(item.get("reliability") or item.get("grade") or reliability)[:1].upper(),
            "year": str(item.get("year") or item.get("published") or "")[:10],
        }

    @staticmethod
    def _dedupe(items):
        seen, out = set(), []
        for x in items:
            key = ((x.get("url") or "").lower() or
                   (x.get("title") or "").casefold() or
                   (x.get("snippet") or "").casefold()[:200])
            if not key or key in seen:
                continue
            seen.add(key)
            out.append(x)
        return out
