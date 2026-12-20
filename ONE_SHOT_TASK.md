# One-Shot Task — สั่งครั้งเดียว ทำจนหน้าสุดท้าย

คำถาม: **“ระบบทำ task จบได้ไหม แบบสั่งครั้งเดียวตั้งแต่หน้าแรกจนถึงหน้าสุดท้าย?”**

คำตอบ: **ได้แล้วครับ** ผ่าน `one_shot_task.py`

ก่อนหน้านี้ Zyphere เก่งในแบบ “ตอบ 1 ครั้งยาว ๆ” (story mode) แต่ยังไม่มีตัวขับงานแบบยาวหลายหน้า โมดูลใหม่นี้เป็นชั้นที่:

```text
PLAN (แบ่งหน้าทั้งหมด) → WRITE หน้า 1 → ... → WRITE หน้า N
→ VERIFY (หน้าไหนสั้นเกินให้เขียนต่อ) → SAVE ไฟล์ → REPORT
```

## หลักการ

1. **รับคำสั่งเดียว** เช่น “เขียนรายงาน 20 หน้าเรื่อง…”
2. **วางโครงทั้งเล่มก่อน** (LLM หรือ fallback แบบ offline ถ้าไม่มี key)
3. **เขียนทีละหน้า** ไม่ข้าม และบังคับความยาวต่อหน้า
4. **ถ้าหน้าไหนตัดสั้น** → ส่งคำสั่ง “เขียนต่อ” อัตโนมัติสูงสุด 4–5 รอบ
5. **รอบซ่อม (repair pass)** ตรวจหน้าที่สั้นกว่าเกณฑ์ อีก 1 รอบ (ตำราใช้เกณฑ์ 80% ของเป้าหมาย)
6. **บันทึกไฟล์จริง** ที่ `data/one_shot/<ชื่อ>_<timestamp>.md`
7. **รายงานตรง ๆ** ถ้าไม่จบ `complete: false` พร้อม error รายหน้า ไม่แกล้งทำเป็นเสร็จ

## โหมดตำรา/บทความมืออาชีพ (auto)

ถ้างานมีคำว่า **ตำรา / หนังสือ / บทความ / คู่มือ / textbook / ebook / manual / guide** ระบบจะ:

- ปรับเป้าหมายขั้นต่ำเป็น **1,800 ตัวอักษรต่อหน้า** และอย่างน้อย **10 ย่อหน้าต่อหน้า**
- ใช้ prompt แบบ “นักเขียน/ผู้เชี่ยวชาญ” บังคับให้มี แนวคิด → เหตุผล → ตัวอย่าง → การประยุกต์ → ข้อควรระวัง → สรุปเชิงปฏิบัติ
- ใช้เกณฑ์ผ่าน **80%** ของเป้าหมาย (งานทั่วไป 60%) ก่อนรายงาน `complete: true`
- ถ้าเป็น **ตำรา/หนังสือ** และไม่ได้ระบุ `pages` ระบบจะขยายจาก 10 → อย่างน้อย 6 หน้า (ถ้าระบุ pages มาเองจะเคารพค่าที่ระบุ)
- แยกโหมดนี้จาก story mode: นิทานยังใช้ directive แบบเล่าเรื่องได้ตามเดิม

สั่งได้สั้น ๆ แบบนี้:

```json
{"action":"write","task":"เขียนตำรา AI สำหรับผู้เริ่มต้น","pages":8,"background":true}
```

หรือใช้ `/api/task/run` ตามปกติก็ตรวจจับโหมดนี้ให้เอง

## ใช้ผ่าน API (แนะนำ: background job ไม่ timeout)

เริ่มงาน (คืน job_id ทันที):
```http
POST /api/task/run
Content-Type: application/json

{
  "task": "เขียนรายงานสรุปกรณี NEC AI Workforce 10 หน้า",
  "pages": 10,
  "min_chars_per_page": 1200,
  "background": true
}
```

เช็กความคืบหน้า/ผล:
```http
POST /api/task/job
{"job_id":"<id>"}
```

ดูงานทั้งหมด:
```http
POST /api/task/jobs
{}
```

ยกเลิกงาน:
```http
POST /api/task/cancel
{"job_id":"<id>"}
```

ทำงานที่ค้าง/paused ต่อ (resume):
```http
POST /api/task/resume
{"job_id":"<id>"}
```

โหมดเดิม (รอจนจบใน request เดียว เฉพาะงานสั้น):
```json
{"task":"...","pages":3,"background":false}
```

ผลลัพธ์:

```json
{
  "ok": true,
  "complete": true,
  "pages_requested": 12,
  "pages_done": 12,
  "pages_ok": 12,
  "total_chars": 15840,
  "repaired_pages": [3, 7],
  "saved_path": "data/one_shot/...md",
  "document": "...ข้อความเต็มตั้งแต่หน้า 1 ถึงหน้า 12...",
  "pages": [{"page":1,"title":"...","chars":1420,"boosted":1,"ok":true}]
}
```

เช็กสถานะ:

```text
GET /api/task/status
GET /api/multi-agent/status   → one_shot_task.ready / complete / pages_done
```

ใช้เป็น tool:

```json
{"tool":"task_run","params":{"task":"เขียนรายงาน 10 หน้าเรื่อง…","pages":10}}
```

ผ่าน `/api/do` แบบคำสั่งเดียว:

```json
{"action":"write","task":"เขียนบทความเชิงลึกเรื่อง…","pages":6,"background":true}
```

(actions ที่ใช้ได้: `write`, `article`, `book`, `longform`, `manual`, `guide`)

## ข้อจำกัดที่ต้องพูดตรง ๆ

- ต้องมี **LLM key** ใน `brain_ensemble` (Render Environment) — ถ้าไม่มีจะตอบ `no AI keys configured` แทนการแต่งข้อความขึ้นมาเอง
- จำหน้าได้สูงสุด 100 หน้าต่อคำสั่ง (กันค่าใช้จ่าย/latency)
- งานที่ต้องการ **ความจริงทางวิชาการ/แหล่งอ้างอิง** ควรเปิด `external_knowledge` ด้วย — โมดูลนี้เน้น “เขียนให้จบ” ไม่ได้การันตีความถูกต้องของข้อเท็จจริง
- ผลที่ได้ควรตรวจสอบก่อนนำไปใช้จริงเสมอ

## ลำดับที่ควรทำหลัง redeploy

1. Redeploy Render
2. `GET /api/task/status` → `ready: true`
3. `POST /api/task/run` ด้วย `pages: 3` ทดสอบก่อน
4. ถ้า `complete: true` และ `saved_path` มีไฟล์ → ค่อยเพิ่มเป็น 10–20 หน้า


## UI status
- ปุ่ม `สถานะระบบ` ในหน้าเว็บเรียก `/api/status` เพื่อดู provider/autonomous/self-brain แบบโปร่งใส
- `/api/agent/run` ใช้สำหรับงานที่ต้องการหลักฐานเว็บ + ขั้นตอน plan/evidence/compose (ตอบพร้อมแหล่งอ้างอิงเมื่อมี)
- ปุ่ม `ทำงานแบบ Agent` ในหน้าเว็บเรียก endpoint นี้และแสดง `steps` + แหล่งอ้างอิงจริงในแชท
- `python app.py` มี entrypoint จริง (HTTP server + autonomous mind) ทำให้ Render start command ทำงานได้ตามที่เอกสารระบุ
