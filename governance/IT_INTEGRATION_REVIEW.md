# IT Integration Review — ตรวจครบวงจรโดยวิศวกร IT

ผ่าน **20/26** · ไม่ผ่าน **6**

| ตรวจ | ผล | หลักฐาน |
|---|---|---|
| login stores zy_token | PASS | index.html setK/setItem zy_token |
| chat logout clears local BEFORE backend call | PASS | zyDoLogout order |
| chat popup logout wired | PASS | amLogout -> zyDoLogout |
| no stale logout alert shipped | PASS | old alert string absent |
| logout button bound to handler | PASS | logoutBtn onclick |
| store account bar present | PASS | STORE.html acctbar + /api/store/me |
| store has my-orders / owner / logout | PASS | 3 store account actions |
| store logout clears local first | PASS | zyLogout order |
| order attaches buyer login | PASS | app.py new_order email |
| order persisted locally + remote KV | PASS | remote KV + merge helper |
| declare reads shared store | PASS | app.py declare |
| fail-closed: no file on self declaration | PASS | payment proof gate |
| owner download receives token | PASS | index.html owner download |
| catalogue has exactly 46 unique books | FAIL | [Errno 2] No such file or directory: '/home/runner/work/zyphere-ai-agent/zyphere-ai-agent/data/commerce.json' |
| 46 distinct cover photo subjects | PASS | queries=46 unique=46 |
| covers use local EDSR super-resolution | PASS | 627px endpoint output reconstructed with EDSR x4 |
| assistant receives live 2026 context | PASS | live context injected into system prompt |
| admin cannot order (UI + backend) | PASS | buy hidden for owner + 403 at API |
| store uses 46 real photographic covers | PASS | real images=46 |
| progress dashboard has 12 departments | PASS | PROGRESS.html cards |
| all 46 sample files exist | PASS | samples/s_*.html count |
| prices | FAIL | [Errno 2] No such file or directory: '/home/runner/work/zyphere-ai-agent/zyphere-ai-agent/data/commerce.json' |
| live /api/store/me gate | FAIL | module 'requests' has no attribute 'get' |
| live my-orders gate | FAIL | module 'requests' has no attribute 'get' |
| live logout reachable | FAIL | module 'requests' has no attribute 'get' |
| live UI ships instant logout | FAIL | module 'requests' has no attribute 'get' |

วิศวกร IT ตรวจครบวงจรจริง — ไม่ใช่รายงานสวย ๆ ถ้า Fail ต้องเข้า relearn
