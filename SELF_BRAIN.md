# Zyphere Self-Brain (สมองพัฒนาตัวเองแบบปลอดภัย)

เป้าหมายตามที่ร้องขอ: ให้ Zyphere เรียนรู้จากประสบการณ์จริง เก็บบทเรียน/ความทรงจำ นำกลับมาใช้พัฒนาเองอัตโนมัติ โดยยึดหลักคุณธรรม และลดการพึ่ง API ภายนอกเมื่อเป็นไปได้

## สิ่งที่ทำได้จริงตอนนี้ (ในโค้ด)
- **Experience memory (local)**: บันทึกบทเรียนจากงานจริง (`data/self_brain/experiences.json`) — ไม่เก็บ secret
- **นำบทเรียนกลับมาใช้**: `/api/ask` จะดึงบทเรียนที่เกี่ยวข้องจาก Self-Brain มาเป็นบริบทก่อนตอบ
- **เรียนรู้จาก autonomous learning**: เมื่อ autonomous cycle บันทึกความรู้ที่ผ่านเกณฑ์ จะบันทึกลง Self-Brain ด้วย
- **Self-eval loop**: `/api/eval/run` บันทึกคะแนนย้อนหลัง; `/api/self-brain/improve` รัน eval + สกัดช่องว่าง + บันทึกบทเรียน
- **Local-first / ลดพึ่ง API ภายนอก**: รองรับโมเดลโลคัลผ่าน Ollama (`OLLAMA_URL`, `OLLAMA_MODEL`) ใน `brain_ensemble.py` (ไม่มีคีย์ภายนอก); ถ้าไม่มี provider ภายนอกระบบจะ fallback ไป local brain
- **Agent-to-agent mailbox (ปลอดภัย/ตรวจสอบได้)**: กล่องข้อความ local (`/api/self-brain/message`, `/api/self-brain/messages`) มี safety gate และไม่เก็บ secret
- **คุณธรรม/ความปลอดภัย**: ใช้ Safety gate เดิมก่อนบันทึก/รับข้อความ; บันทึกเฉพาะบทเรียนที่ตรวจสอบได้

## ข้อจำกัดที่ต้องตรงไปตรงมา
- ระบบนี้ **ไม่ได้ฝึก/อัปเดตน้ำหนักโมเดล** และไม่ได้คัดลอกความรู้ภายในโมเดล/API ของผู้อื่นมาเป็นน้ำหนักของตัวเอง
- “พัฒนาตัวเอง” หมายถึง: เก็บบทเรียนที่ตรวจสอบได้, จัดลำดับ, นำกลับมาใช้, วัดผลด้วย eval, และปรับพฤติกรรมการทำงาน
- การคุยกับ AI ตัวอื่นภายนอกจริง ต้องมี connector/protocol เฉพาะและสิทธิ์ที่ตั้งค่าเอง (ตอนนี้มี mailbox local/auditable เป็นฐาน)

## API
- `GET /api/self-brain/status`
- `GET /api/self-brain/experiences?q=...&limit=10`
- `POST /api/self-brain/remember` `{kind,title,lesson,outcome,source,evidence,confidence}`
- `POST /api/self-brain/message` `{from,to,message,channel,meta}`
- `GET /api/self-brain/messages?box=inbox|outbox&limit=50`
- `POST /api/self-brain/improve` (รัน eval + บันทึกบทเรียน)

## ENV (ไม่ใส่ secret ในโค้ด)
- `OLLAMA_URL=http://localhost:11434` (เปิดใช้โมเดล local)
- `OLLAMA_MODEL=llama3.2`
- ใช้ `AUTONOMOUS_*` เดิมสำหรับความถี่การเรียนรู้อัตโนมัติ


## Agent loop (transparent)
- `POST /api/agent/run` {task} ทำ loop แบบโปร่งใส: plan -> evidence (web/wiki) -> compose -> answer พร้อม `steps` และ `evidence` URLs
- `/api/ask` จะแนบ `evidence` metadata และเพิ่มส่วนแหล่งอ้างอิงเมื่อคำถามต้องการข้อมูลล่าสุด/ปัจจุบัน
- ไม่มีการแต่งแหล่งอ้างอิง; ถ้าไม่มีหลักฐานจะบอกตรง ๆ
