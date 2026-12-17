# Zyphere Advanced AI Stack

ชุดโมดูลที่เพิ่มความสามารถ "คิดหลายชั้น + ค้นข้อมูลภายนอก + ตรวจสอบความถูกต้อง" ให้ Zyphere โดยไม่ต้องฝังความลับในโค้ด

## 1. สถาปัตยกรรม Multi-Agent

`multi_agent.py` — `MultiAgentSystem.solve(problem, context, use_llm, rounds, sources)`

| Agent | หน้าที่ |
|---|---|
| Planner | แยกโจทย์เป็น sub-questions + คำค้นหา |
| Researcher | ดึงหลักฐานจาก web / academic / Wikipedia / knowledge base / repo |
| Analyst | สร้าง reasoning map + คำตอบเบื้องต้น (ใช้ ensemble LLM ถ้ามี key) |
| Critic | โต้แย้งคำตอบ: overclaim, ขาดข้อจำกัด, ขัดแย้งกับหลักฐาน |
| Verifier | เทียบคำกล่าวอ้างกับหลักฐาน ให้คะแนน confidence |
| Synthesizer | สังเคราะห์คำตอบสุดท้ายพร้อมแหล่งที่มาและสิ่งที่ต้องตรวจเพิ่ม |

ผลลัพธ์มี `trace` ทุกขั้นตอน → ตรวจสอบได้ว่า AI คิดอย่างไร

## 2. External Knowledge Hub

`external_knowledge.py` — `ExternalKnowledge`

แหล่งข้อมูลที่รองรับ:

- **Web:** Serper (`SERPER_API_KEY`) → Google CSE (`GOOGLE_SEARCH_API_KEY` + `GOOGLE_CSE_ID`) → `search_web()` เดิมของแอป → DuckDuckGo Instant Answer (ไม่ต้องใช้ key)
- **Academic DB:** `ResearchLibrary` ของโปรเจกต์ → OpenAlex + Crossref (keyless)
- **Wikipedia:** MediaWiki open API
- **Knowledge Base:** `data/knowledge.json` (ค้น/เพิ่ม/อัปเดตแบบ dedupe ตาม topic)
- **Repo corpus:** `.md`, `.txt`, `.py`, `.json` ในรีโป (index ในหน่วยความจำ เร็ว)

การค้นหาทำ parallell ด้วย `ThreadPoolExecutor` แล้ว dedupe + rank ตาม reliability (`A` > `B` > `C` > `D`) และความตรงกับคำค้น

## 3. Advanced Reasoning Engine

`advanced_reasoning.py` — `AdvancedReasoningEngine`

ต่อยอด `ReasoningEngine` เดิมด้วย:

- MECE decomposition + ตรวจส่วนทับซ้อน
- แยก ข้อเท็จจริง / ความเห็น / สมมติฐาน / ทฤษฎี / การคาดการณ์
- Claim → evidence map พร้อมระดับความเชื่อมั่น
- Causal chain + ตัวแปรอื่นที่อธิบายผลเดียวกัน
- Second-order thinking, inversion, counterfactual
- ตรวจ contradictions + ให้เกรด A/B/C + confidence score
- `critique()` และ `synthesize()` สำหรับ multi-agent

ทำงานได้แม้ไม่มี key/อินเทอร์เน็ต (โครงสร้างการคิด + ระบุว่ายังไม่มีหลักฐานตามความจริง)

## 4. การตั้งค่า (Environment Variables)

ดูรายชื่อตัวแปรทั้งหมดได้ใน `.env.example` (เป็นแค่ตัวอย่าง — **ไม่มีค่าจริง**)

### บน Render (แนะนำ)

เข้า **Service → Environment → Add Environment Variable** แล้วใส่เฉพาะตัวที่ต้องใช้:

```text
GITHUB_TOKEN=...                         # สำหรับ auto-backup (Contents: Read and write)
GITHUB_AUTO_BACKUP=1
GITHUB_BACKUP_REPO=Vorakan-yakham/zyphere-ai-agent
GITHUB_BACKUP_BRANCH=main
GITHUB_BACKUP_DIR=data/backup

SERPER_API_KEY=...                       # ไม่บังคับ — ถ้าไม่ใส่ใช้ DuckDuckGo/OpenAlex/Crossref
GOOGLE_SEARCH_API_KEY=...
GOOGLE_CSE_ID=...

GROQ_API_KEY=...                         # ไม่บังคับ — LLM "ครูคิด" ของ brain_ensemble.py
OPENROUTER_API_KEY=...
GEMINI_API_KEY=...
```

ใส่แล้วกด **Save** → **Redeploy**

### ในเครื่อง (PowerShell)

```powershell
$env:SERPER_API_KEY = "..."
# หรือถาวร: setx SERPER_API_KEY "..." แล้วปิด/เปิด PowerShell ใหม่
```

> อย่าใส่ค่าเหล่านี้ในโค้ด/ไฟล์ที่ commit ขึ้น repo — ใช้ Environment เท่านั้น

## 5. API ที่เพิ่ม

### GET

| Endpoint | รายละเอียด |
|---|---|
| `/api/multi-agent/status` | สถานะ agent, knowledge, reasoning, ว่ามี LLM key หรือไม่ |
| `/api/external/search?q=...&n=5&sources=web,academic,wikipedia,knowledge,repo` | ค้นทุกแหล่งแบบรวม |
| `/api/knowledge/external/search?q=...&limit=10` | ค้นเฉพาะ knowledge base |

### POST

| Endpoint | Body ตัวอย่าง |
|---|---|
| `/api/multi-agent/solve` | `{"problem":"...", "context":{}, "use_llm":false, "rounds":1, "sources":["web","knowledge"]}` |
| `/api/advanced-reason/solve` | `{"problem":"...", "evidence":[...], "offline":true, "depth":"deep"}` |
| `/api/external/ingest` | `{"topic":"...","summary":"...","points":[],"source":"...","reliability":"A"}` |
| `/api/external/index-repo` | `{"max_files":250}` |

### Tool Orchestrator (`POST /api/tools/run`)

เพิ่ม 4 tool:

- `external_search` — `{query, n, sources}`
- `knowledge_search` — `{query, limit}`
- `multi_agent` — `{problem, context, use_llm, rounds, sources}`
- `advanced_reason` — `{problem, evidence, depth}`

## 6. ทดสอบในเครื่อง

```powershell
$py = "C:\Users\vornl\AppData\Local\Programs\Python\Python312\python.exe"
cd C:\Users\vornl\zyphere-ai-agent
& $py -m py_compile advanced_reasoning.py external_knowledge.py multi_agent.py tools.py app.py
& $py -c "import app; print(bool(app.MULTI_AGENT), bool(app.EXT_KNOWLEDGE), bool(app.ADV_REASON))"
```

ผลที่ควรเห็น: `COMPILE_OK` และ `True True True`

## 7. อัปโหลดอัตโนมัติหลังแก้โค้ด

`auto_upload_after_edit.ps1` จะอ่าน `GITHUB_TOKEN` จาก **User environment** (ค่าที่ `setx` ไว้) โดยไม่พิมพ์ค่าออกมา แล้วอัปโหลดไฟล์ที่เปลี่ยนขึ้น repo ทันที

```powershell
cd C:\Users\vornl\zyphere-ai-agent
powershell -ExecutionPolicy Bypass -File .\auto_upload_after_edit.ps1
```

ระบุไฟล์เฉพาะได้ เช่น:

```powershell
powershell -ExecutionPolicy Bypass -File .\auto_upload_after_edit.ps1 -Files "app.py","tools.py"
```

> ในการทำงานกับผู้ช่วย: หลังแก้โค้ดทุกครั้งให้รันสคริปต์นี้เป็นขั้นตอนสุดท้ายโดยอัตโนมัติ

## 7.1 คิดเองเป็น (Autonomous Thinking)

`autonomous_thinking.py` ทำให้ระบบตั้งคำถามกับตัวเองจากเป้าหมาย/ความรู้เดิม แล้ววิเคราะห์→วิจารณ์→เรียนรู้กลับเข้า knowledge base แบบไม่ต้องรอ prompt:

```powershell
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/autonomous/cycle" `
  -ContentType "application/json" -Body '{"learn":true}'
GET /api/autonomous/status
POST /api/autonomous/start | /api/autonomous/stop | /api/autonomous/trigger
```

ดูหลักการเขียน/env ทั้งหมดได้ใน `AUTONOMOUS_THINKING.md`

## 7.2 Story Mode (เล่านิทานยาว ๆ)

คำสั่งบังคับ + tool `story` + `POST /api/story/tell` อยู่ใน `STORY_MODE.md`
เมื่อผู้ใช้พูดคำว่า “นิทาน / เล่าให้ฟัง / story” ระบบจะฉีด directive ให้เล่าแบบมีฉาก ตัวละคร ความตึงเครียด บทสนทนา และตอนจบ ยาว ๆ ไม่ใช่โครงสั้น ๆ

## 8. ความปลอดภัย

- ไม่มี API key/token ถูกเขียนลงไฟล์ใน repo
- ค้นหาแบบ open/public APIs เท่านั้น ไม่ bypass paywall
- ทุกคำตอบแยก "หลักฐานมี" กับ "ยังไม่รู้" และแสดงระดับความเชื่อมั่น
- ถ้าเจอโจทย์ผิดกฎหมาย/พนัน/ความรุนแรง ระบบปฏิเสธก่อนประมวลผล
