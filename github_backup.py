import os, json, time, threading, base64

try:
    import requests as _rq
except Exception:
    _rq = None

REPO = os.environ.get("GITHUB_BACKUP_REPO", "Vorakan-yakham/zyphere-ai-agent").strip()
BRANCH = os.environ.get("GITHUB_BACKUP_BRANCH", "main").strip() or "main"
BACKUP_DIR = os.environ.get("GITHUB_BACKUP_DIR", "data/backup").strip().strip("/")
AUTO_ENABLED = os.environ.get("GITHUB_AUTO_BACKUP", "").strip().lower() in ("1", "true", "yes", "on")
try:
    DEBOUNCE_SEC = max(15, int(float(os.environ.get("GITHUB_BACKUP_DEBOUNCE_SEC", "90") or 90)))
except Exception:
    DEBOUNCE_SEC = 90


def _safe_name(name):
    name = str(name or "file.txt").replace("\\", "/").lstrip("/")
    parts = []
    for p in name.split("/"):
        p = "".join(c if c.isalnum() or c in "-_." else "_" for c in p).strip("._")
        if p:
            parts.append(p[:120])
    return "/".join(parts)[:240] or "file.txt"


class GitHubBackup:
    def __init__(self, path, data_dir=None):
        self.path = path
        self.data_dir = data_dir
        self.lock = threading.RLock()
        self.log = []
        self._pending = {}
        self._timer = None
        self._last_auto = 0
        self._last_error = ""
        self._load()

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                self.log = (json.load(f) or {}).get("log", [])
        except Exception:
            self.log = []

    def save(self):
        with self.lock:
            try:
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                with open(self.path, "w", encoding="utf-8") as f:
                    json.dump({"log": self.log[-500:]}, f, ensure_ascii=False, indent=2)
            except Exception:
                pass

    def token(self):
        return (os.environ.get("GITHUB_TOKEN", "") or os.environ.get("GH_TOKEN", "")).strip()

    def enabled(self):
        return bool(self.token() and _rq)

    def status(self):
        tok = self.token()
        ok = False
        login = ""
        err = ""
        if tok and _rq:
            try:
                r = _rq.get(
                    "https://api.github.com/user",
                    headers={"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json"},
                    timeout=15,
                )
                ok = r.ok
                if r.ok:
                    login = (r.json() or {}).get("login", "")
                else:
                    err = str(r.status_code)
            except Exception as e:
                err = str(e)[:120]
        elif tok and not _rq:
            err = "requests module unavailable"
        return {
            "ok": True,
            "github_auth": ok,
            "login": login,
            "repo": REPO,
            "branch": BRANCH,
            "backup_dir": BACKUP_DIR,
            "auto_enabled": AUTO_ENABLED,
            "auto_configured": bool(tok) and AUTO_ENABLED,
            "debounce_sec": DEBOUNCE_SEC,
            "files_logged": len(self.log),
            "last_auto": self._last_auto,
            "last_error": self._last_error or err,
            "url": "https://github.com/" + REPO,
            "note": "Set GITHUB_TOKEN (Contents: read/write). Optional: GITHUB_BACKUP_REPO, GITHUB_BACKUP_BRANCH, GITHUB_BACKUP_DIR, GITHUB_AUTO_BACKUP=1.",
        }

    def _headers(self):
        return {"Authorization": "Bearer " + self.token(), "Accept": "application/vnd.github+json"}

    def _target_path(self, name):
        name = _safe_name(name)
        if BACKUP_DIR:
            return BACKUP_DIR + "/" + name.lstrip("/")
        return name

    def backup(self, files=None):
        """Upload files to GitHub via Contents API. files=[{name, content}]"""
        files = files or []
        if not files:
            return {"ok": False, "error": "no files"}
        tok = self.token()
        if not tok:
            return {"ok": False, "error": "GITHUB_TOKEN not set"}
        if not _rq:
            return {"ok": False, "error": "requests module unavailable"}
        api = "https://api.github.com/repos/" + REPO + "/contents/"
        written, errors = [], []
        for item in files[:120]:
            name = self._target_path(item.get("name", "file.txt"))
            content = item.get("content", "")
            if not isinstance(content, str):
                content = json.dumps(content, ensure_ascii=False, indent=2)
            sha = None
            try:
                g = _rq.get(api + name, headers=self._headers(), params={"ref": BRANCH}, timeout=15)
                if g.ok:
                    sha = (g.json() or {}).get("sha")
            except Exception:
                pass
            payload = {
                "message": "Zyphere auto-backup: " + os.path.basename(name),
                "content": base64.b64encode(content.encode("utf-8")).decode(),
                "branch": BRANCH,
            }
            if sha:
                payload["sha"] = sha
            try:
                r = _rq.put(api + name, headers=self._headers(), json=payload, timeout=30)
                if r.ok:
                    written.append(name)
                else:
                    detail = ""
                    try:
                        detail = ((r.json() or {}).get("message") or "")[:120]
                    except Exception:
                        detail = r.text[:120]
                    errors.append(name + ": " + str(r.status_code) + (" " + detail if detail else ""))
            except Exception as e:
                errors.append(name + ": " + str(e)[:120])
        rec = {"ok": bool(written) and not errors, "partial": bool(written) and bool(errors), "files": written, "errors": errors, "t": int(time.time()), "repo": REPO, "branch": BRANCH}
        with self.lock:
            self.log.append(rec)
            self._last_error = "; ".join(errors[:2])
        self.save()
        return rec

    def backup_core(self, reason="auto"):
        """Backup core Zyphere data files."""
        if not self.data_dir:
            return {"ok": False, "error": "data_dir not configured"}
        names = ["memory.json", "knowledge.json", "learning.json", "watch.json"]
        files = []
        for name in names:
            path = os.path.join(self.data_dir, name)
            if not os.path.exists(path):
                continue
            try:
                with open(path, "r", encoding="utf-8") as f:
                    content = f.read()
                # skip empty/default-ish tiny files? keep them anyway for completeness
                json.loads(content)
                files.append({"name": name, "content": content})
            except Exception:
                continue
        if not files:
            return {"ok": False, "error": "no core files found"}
        res = self.backup(files)
        res["reason"] = reason
        res["count"] = len(files)
        if res.get("ok") or res.get("partial"):
            self._last_auto = int(time.time())
        return res

    def schedule_auto(self, reason="change", delay=None):
        """Debounced auto-backup of core data files."""
        if not AUTO_ENABLED or not self.token():
            return False
        wait = DEBOUNCE_SEC if delay is None else max(5, int(delay))
        with self.lock:
            self._pending[reason] = int(time.time())
            if self._timer and self._timer.is_alive():
                return True
            self._timer = threading.Thread(target=self._auto_worker, args=(wait,), daemon=True)
            self._timer.start()
            return True

    def _auto_worker(self, wait):
        time.sleep(wait)
        while True:
            with self.lock:
                reasons = list(self._pending.keys())
                self._pending.clear()
            if not reasons:
                return
            try:
                self.backup_core(reason=",".join(reasons[:5]))
            except Exception as e:
                with self.lock:
                    self._last_error = str(e)[:160]
            # if new changes arrived during backup, loop once more after short wait
            time.sleep(2)
            with self.lock:
                if not self._pending:
                    self._timer = None
                    return
