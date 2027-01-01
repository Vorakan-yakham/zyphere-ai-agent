# Zyphere COMPLETE21 — AI Agent + Knowledge + Watchlist + Self-Learning + Video Maker + Long-Article Reader (ไซเฟอร์)

Zyphere เป็นผู้ช่วย AI ภาษาไทย/อังกฤษที่ทำงานผ่านเว็บ ต่อยอดจาก COMPLETE20 (อ่านยาวจบ / ไฟล์ PDF-DOCX-XLSX-PPTX / กันตัดกลางคัน) โดยเพิ่ม **ความจำถาวรแบบพกพา, watchlist, สรุปความเคลื่อนไหวเชิงรุก, ประวัติการเรียนรู้, จุดคืนสภาพอัตโนมัติ และ remote KV** เพื่อให้ข้อมูลอยู่รอดแม้ Render ฟรีรีสตาร์ท

## ความสามารถหลัก

- **สนทนาเป็นธรรมชาติ**: บุคลิกคงเส้นคงวา เข้าใจบริบทต่อเนื่อง ตอบกระชับเหมือนคุยกับคน
- **Agent ใช้เครื่องมือเอง**: ค้นเว็บ อ่านหน้าเว็บ ดูเวลา/อากาศ บันทึกความจำ และเรียนรู้หัวข้อใหม่
- **ความจำสะสม**: เก็บโปรไฟล์ ข้อเท็จจริง ความชอบ และโน้ต/บทเรียนลง `data/memory.json`
- **คลังความรู้ (ใหม่)**: ไซเฟอร์เรียนรู้หัวข้อต่าง ๆ แล้วสรุปเป็นโน้ตพร้อมแหล่งอ้างอิง เก็บใน `data/knowledge.json`
  - ค้นหา/ดู/ลบ/ล้างความรู้ได้จากเมนู **ตั้งค่า → คลังความรู้ / การเรียนรู้**
  - ความรู้ที่เกี่ยวข้องจะถูกแนบเป็นบริบทให้ AI ตอนตอบคำถามโดยอัตโนมัติ
  - เปิดโหมด Agent แล้วสั่งว่า “เรียนรู้เพิ่มเรื่อง ...” หรือให้ไซเฟอร์เรียกเครื่องมือ `learn_topic` / `recall_knowledge` เองได้
- **การเรียนรู้ตามตาราง (ใหม่)**: มีหลักสูตรหมุนเวียน 53 หัวข้อ (วิทยาศาสตร์ ประวัติศาสตร์ เศรษฐศาสตร์ สุขภาพ จิตวิทยา ทักษะการเรียนรู้ ฯลฯ)
  - เซิร์ฟเวอร์ตั้งเวลาเรียนรู้ทุก 6 ชั่วโมง (ปรับได้ 1–168 ชม. ในหน้าเว็บ)
  - ทำงานเบื้องหลังเป็น job มี progress ให้ดู
  - ถ้าเซิร์ฟเวอร์หลับ/ออฟไลน์ จะเรียนรู้ต่อเมื่อตื่นมา และมี `/api/learn/tick` สำหรับเรียกจาก cron ภายนอกได้
- **สร้างวิดีโอ**: สั่งสร้างคลิปสั้นจากหัวข้อ ระบบจะวางโครงเรื่อง ค้นภาพปลอดลิขสิทธิ์ ใส่ข้อความ สร้างเสียงบรรยายไทย/อังกฤษ และประกอบเป็น **MP4 1280×720** พร้อมเครดิตภาพ
- **แหล่งภาพฟรีที่รองรับ**
  - **Openverse** (ไม่ต้องมีคีย์) — ภาพ CC0 / Public Domain / CC BY
  - **Wikimedia Commons** (ไม่ต้องมีคีย์) — ใช้เป็นแหล่งสำรอง
  - **Pexels / Pixabay / Unsplash** (ไม่บังคับ; ใส่คีย์ผ่าน environment variable เพื่อคุณภาพ/ตัวเลือกเพิ่ม)
- **เสียงพูด**: TTS ผ่านเซิร์ฟเวอร์ (`/tts`) หรือเสียงในเบราว์เซอร์ พร้อมตัดอีโมจิ/สัญลักษณ์ที่ไม่ใช่คำพูดออกก่อนอ่าน
- **อ่านเอกสารยาวจนจบ (ใหม่)**: แนบไฟล์ยาวหรือวางบทความยาว ๆ แล้วสั่งสรุป ระบบจะแบ่งอ่านทีละส่วน สรุปย่อย แล้วเรียบเรียงคำตอบสุดท้ายให้ครบทุกประเด็น — ไม่ตัดกลางคัน
  - รองรับไฟล์ข้อความ, **PDF, DOCX, XLSX/XLS, PPTX** และไฟล์ข้อความอื่น ๆ สูงสุด ~200,000 ตัวอักษรต่อไฟล์
  - แสดงความคืบหน้า “กำลังอ่านส่วนที่ n/N” ระหว่างทำงาน
  - คำตอบที่ยาวเกินขีดจำกัดของโมเดลจะถูกขอต่อโดยอัตโนมัติจนจบ
- **ความสามารถเดิม**: แนบ/อ่านไฟล์หลายชนิด, ประวัติแชท, โหมดเสียงต่อเนื่อง, โหมดเขียนโค้ด, โหมดมืด, มือถือ
- **Watchlist (COMPLETE21)**: เพิ่มหัวข้อที่อยากให้ไซเฟอร์คอยอัปเดต ระบบจะเรียนรู้หัวข้อเหล่านี้ก่อนหลักสูตรหมุนเวียน
- **สรุปเชิงรุก (COMPLETE21)**: เปิดแอปขึ้นการ์ดสรุปตอนคุณไม่อยู่ พร้อมคำแนะนำว่าควรทำต่ออะไร
- **คำสั่งในแชท (COMPLETE21)**: `ติดตามหัวข้อ ...`, `มีอะไรใหม่`, `จำไว้ว่า ...` ใช้ได้แม้ปิดโหมด Agent
- **สำรอง/กู้คืน + snapshot (COMPLETE21)**: ระบบสร้างจุดคืนสภาพก่อนล้างคลัง/กู้คืน/ดึงข้อมูล
- **Remote KV (COMPLETE21)**: เก็บความจำ/ความรู้/การเรียนรู้/watchlist บนคลาวด์ด้วย Upstash Redis REST
- **สมองในบ้านที่เทรนเอง (v27 — `zy_brain.py`)**: โมเดลภาษาสถิติที่สร้างและเทรนจากข้อมูลของ Zyphere เองโดย **ไม่เรียก LLM ภายนอก** (tokenizer ภาษาไทยแบบ character trigram + inverted index + trigram LM + วัด recall@4 ในตัว)
  - เรียนรู้ต่อเนื่องจากบทสนทนา, คลังความรู้, ประสบการณ์, ผลเรียนรู้โลก และหลักฐานเว็บจริง แล้วเทรนซ้ำอัตโนมัติ
  - ตั้ง `ZY_BRAIN_ONLY=1` เพื่อบังคับให้ `/api/ask` ใช้สมองในบ้านเพียงอย่างเดียว (ไม่พึ่งผู้ให้บริการภายนอกเลย)
  - endpoint: `GET /api/zy-brain/status`, `POST /api/zy-brain/train`, `GET /api/status` (ฟิลด์ `zy_brain`)
  - **ตามตรง**: นี่คือโมเดลในบ้านที่เทรนจากคลังข้อมูลของตัวเอง ไม่ใช่ LLM ขนาดใหญ่ที่เทรนจากศูนย์ จึงยังไม่เทียบความลื่นไหล/ความรู้ทั่วไปของโมเดลใหญ่ได้ แต่พัฒนาได้จริงตามข้อมูลที่สะสม
- **วิเคราะห์ลิงก์เพลง/วิดีโอจากข้อมูลจริง**: เมื่อส่งลิงก์ YouTube ระบบดึง metadata (ชื่อ/ช่อง/ความยาว/ยอดวิว/คำอธิบาย) + ค้นหลักฐานสาธารณะที่อ้างอิงได้ (Wikipedia/เว็บเปิด) มาวิเคราะห์ให้ทันที โดยบอกชัดว่าไม่ได้ฟังเสียงหรือดูวิดีโอจริง (ยกเว้นมี transcript/เนื้อเพลง/ไฟล์ให้)

## การติดตั้งและใช้งาน

ต้องมี Python 3.9+ และอินเทอร์เน็ต (สำหรับค้นภาพ TTS และการเรียนรู้)

```bash
pip install -r requirements.txt
python app.py
```

เปิดเบราว์เซอร์ที่ `http://localhost:8000`

- กด **ตั้งค่า** แล้วใส่คีย์ AI อย่างน้อย 1 รายการ (Groq / Gemini / OpenRouter / Hugging Face)
- ช่อง **เซิร์ฟเวอร์ Zyphere** ใช้ระบุ backend สำหรับเสียง/วิดีโอ/Agent/การเรียนรู้
  - ถ้าเปิดหน้าเว็บผ่าน `python app.py` หรือ Render โดยตรง ระบบจะตรวจพบ backend ให้อัตโนมัติ (เว้นว่างได้)
  - ถ้าเปิดหน้าเว็บจากที่อื่น (เช่น GitHub Pages) ให้ใส่ URL ของ backend เช่น `https://zyphere-ai-agent.onrender.com`
- เปิด **โหมด Agent** เพื่อให้ค้นเว็บ/อ่านเว็บ/จำข้อมูล/เรียนรู้ได้
- เปิด **คลังความรู้** ที่เมนูตั้งค่า เพื่อดูความรู้ที่สะสมไว้ หรือสั่งเรียนรู้หัวข้อใหม่
- สั่งวิดีโอโดยกดปุ่ม **วิดีโอ** (ไอคอนฟิล์ม) หรือพิมพ์ เช่น
  - `สร้างวิดีโอ เรื่อง ประโยชน์ของการออกกำลังกาย 30 วินาที`
  - `ทำคลิป เกี่ยวกับ เมืองหลวงน่าเที่ยวในเอเชีย 45 วินาที`

## การอ่านเอกสารยาว (COMPLETE20)

ปัญหาเดิม: ระบบตัดข้อความที่ ~6,000 ตัวอักษร, ตั้งเพดานคำตอบต่ำ, และไม่สนใจสัญญาณว่าโมเดลตอบไม่จบ ทำให้สรุปบทความยาวขาดกลางทาง

วิธีใหม่:

1. **อ่านครบทุกส่วน**: ข้อความถูกแบ่งเป็นก้อนละ ~7,000 ตัวอักษร ตามขอบเขตย่อหน้า/ประโยค แล้วสรุปทีละก้อน
2. **รวมบันทึกสาระ**: ถ้าบันทึกย่อยเยอะเกินไป ระบบจะรวมเป็นชุดเล็กลงก่อน
3. **เรียบเรียงครั้งสุดท้าย**: สร้างคำตอบตามคำขอของผู้ใช้ (สรุป/วิเคราะห์/ตอบคำถาม) โดยสั่งให้เขียนจนจบและห้ามทิ้งประเด็น
4. **กันคำตอบถูกตัด**: ตรวจ `finish_reason` / `finishReason` แล้วขอให้โมเดลเขียนต่ออัตโนมัติสูงสุด 3 รอบ
5. **กันค้าง**: ทุกคำขอมี timeout แบบนับจากข้อมูลล่าสุด และลองใหม่เมื่อโดน rate limit (429) โดยรอตามที่ผู้ให้บริการแนะนำ
6. **แสดงความคืบหน้า**: UI ใช้การวาดแบบ throttle จึงไม่หนักเครื่อง และบอกว่ากำลังอ่านส่วนไหน

ขีดจำกัดที่ควรรู้: ไฟล์สแกน PDF ที่เป็นรูปภาพยังอ่านข้อความไม่ได้ (ต้องมี OCR) และเอกสารที่ใหญ่กว่า 200,000 ตัวอักษรจะถูกตัดที่เพดานนี้

## COMPLETE21 — ความจำถาวร / ติดตาม / สรุปเชิงรุก

- **Watchlist**: เพิ่ม/เลิกติดตามหัวข้อได้ในคลังความรู้ หัวข้อถึงกำหนดจะเรียนรู้ก่อนหลักสูตรอื่น และแจ้งเมื่อมีฉบับใหม่

- **Briefing**: การ์ดสรุปตอนคุณไม่อยู่ แสดงความรู้ใหม่ หัวข้อที่อัปเดต ประวัติ และคำแนะนำ
- **คำสั่งในแชท**: `ติดตาม AI ล่าสุด`, `มีอะไรใหม่`, `จำไว้ว่า ...` ใช้ได้แม้ปิด Agent
- **ความจำอัตโนมัติ**: สกัดข้อเท็จจริง/ความชอบจากบทสนทนาแล้วบันทึกทันทีเมื่อเชื่อมเซิร์ฟเวอร์
- **ประวัติการเรียนรู้ + snapshot**: ดูย้อนหลังและกู้คืนจากจุดคืนสภาพอัตโนมัติได้
- **Remote KV**: ดันข้อมูลขึ้นคลาวด์ด้วย Upstash REST แล้วดึงกลับตอน restart

## การเรียนรู้และคลังความรู้ทำงานอย่างไร

1. ผู้ใช้กดเรียนรู้หัวข้อ หรือเซิร์ฟเวอร์ถึงรอบเวลาที่ตั้งไว้
2. ระบบดึงข้อมูลจาก Wikipedia (ไทย/อังกฤษ) เป็นหลัก ถ้าไม่พอจึงเสริมจากเว็บที่คัดคุณภาพ
3. สรุปเป็นโน้ต: หัวข้อ, สรุป, ประเด็นสำคัญ, แท็ก, แหล่งอ้างอิง
   - ค่าเริ่มต้นใช้การสกัดข้อความ (extractive) จากย่อหน้าที่สะอาด
   - ถ้าตั้งคีย์ LLM ฝั่งเซิร์ฟเวอร์ จะสรุปด้วย AI คุณภาพสูงขึ้น
4. บันทึกลง `data/knowledge.json` (หัวข้อซ้ำจะอัปเดตเป็นฉบับใหม่)
5. ตอนสนทนา ระบบค้นความรู้ที่เกี่ยวข้อง (สูงสุด 4 เรื่อง) แนบเป็นบริบทให้โมเดลใช้ตอบ

### คีย์ LLM ฝั่งเซิร์ฟเวอร์ (ไม่บังคับ แต่แนะนำ)

คีย์ที่ใส่ในหน้าเว็บใช้ฝั่งเบราว์เซอร์ ไม่สามารถใช้สรุปฝั่งเซิร์ฟเวอร์ได้ หากต้องการสรุปคุณภาพสูงให้ตั้ง environment variable บน Render:

```bash
GROQ_API_KEY=...
OPENROUTER_API_KEY=...
GEMINI_API_KEY=...
# ไม่บังคับ: ระบุโมเดลเอง
LEARN_LLM_MODEL=...
# ไม่บังคับ: ป้องกัน /api/learn/tick ด้วยโทเคน
LEARN_TOKEN=...
# ไม่บังคับ: ป้องกันสำรอง/กู้คืน/ดึงจากคลาวด์
BACKUP_TOKEN=...
```

ถ้าไม่ตั้ง ระบบยังเรียนรู้ได้ด้วยการสกัดข้อความ

### Remote KV (ไม่บังคับ)

```bash
REMOTE_KV_URL=https://xxx.upstash.io
REMOTE_KV_TOKEN=...
```

ใช้ Upstash Redis REST (`/set/<key>`, `/get/<key>`) เก็บ `zyphere:memory`, `zyphere:knowledge`, `zyphere:learning`, `zyphere:watch` ระบบดันอัตโนมัติเมื่อมีการเปลี่ยนแปลง และดึงกลับตอนสตาร์ท หาก Render รีสตาร์ทและ `data/` หาย ข้อมูลจะกลับมาจากคลาวด์

## การสร้างวิดีโอทำงานอย่างไร

1. หน้าเว็บใช้คีย์ AI ของคุณสร้างโครงเรื่อง (ถ้าไม่มีคีย์จะใช้โครงสำรอง)
2. ส่งงานไปที่ `POST /api/video` (ทำงานเบื้องหลังเป็น job)
3. เซิร์ฟเวอร์ค้นภาพจากแหล่งฟรี แล้วดาวน์โหลดภาพที่เหมาะสม
4. สร้างฉากด้วย Pillow (ครอปภาพ + ใส่ข้อความไทย/อังกฤษ)
5. สร้างเสียงบรรยายด้วย edge-tts
6. เรนเดอร์แต่ละฉากและรวมเป็น MP4 ด้วย ffmpeg (ผ่าน `imageio-ffmpeg`)
7. หน้าเว็บ poll สถานะที่ `GET /api/video/status?id=...` แล้วแสดงวิดีโอให้เล่น/ดาวน์โหลด

ไฟล์วิดีโอจะอยู่ใน `media/` และเข้าถึงได้ที่ `/media/video_xxx.mp4`

## API หลัก

| Endpoint | วิธี | หน้าที่ |
|---|---|---|
| `/api/health` | GET | ตรวจสถานะ/เวอร์ชัน/ฟีเจอร์ |
| `/api/search?q=...` | GET | ค้นเว็บ |
| `/api/fetch?url=...` | GET | อ่านเนื้อหาหน้าเว็บ |
| `/api/memory` | GET/POST | อ่าน/อัปเดตความจำ |
| `/api/knowledge?q=...&limit=...` | GET | ค้น/ดูคลังความรู้ |
| `/api/knowledge` | POST | ลบ (`{"delete":"id"}`) หรือล้าง (`{"clear":true}`) |
| `/api/learn/config` | GET/POST | อ่าน/ปรับการตั้งค่าการเรียนรู้ |
| `/api/learn` | POST | เริ่มเรียนรู้ (`topic` หรือ `{"rotate":true,"count":1}`) |
| `/api/learn/status?id=...` | GET | ดูสถานะ job / รายการ job |
| `/api/learn/once` | POST | เรียนรู้ทันทีแบบรอผล (`{"topic":"..."}`) |
| `/api/learn/tick` | GET | ให้ cron ภายนอกเรียกให้เรียนรู้หนึ่งรอบ |
| `/api/images?q=...&n=...` | GET | ค้นภาพฟรี (ทดสอบแหล่งภาพ) |
| `/api/video` | POST | สร้างงานวิดีโอ (`topic`, `lang`, `seconds`, `script`, `style`, `rate`) |
| `/api/video/status?id=...` | GET | ดูสถานะ/ลิงก์วิดีโอ/เครดิต |
| `/api/video/list` | GET | รายการงานล่าสุด |
| `/tts?text=...&lang=th` | GET | เสียงพูด MP3 |
| `/api/watch` | GET/POST | ดู/เพิ่ม/ลบ/ล้างหัวข้อติดตาม |
| `/api/briefing?since=...` | GET | สรุปความเคลื่อนไหว + คำแนะนำ |
| `/api/learn/history` | GET | ประวัติการเรียนรู้ |
| `/api/backup` | GET | ดาวน์โหลดไฟล์สำรอง (ต้องใช้ `token`) |
| `/api/restore` | POST | กู้คืนจากไฟล์ (ต้อง `token` + `confirm`) |
| `/api/snapshots` | GET/POST | รายการ/สร้างจุดคืนสภาพ |
| `/api/snapshots/restore` | POST | กู้คืนจากจุดคืนสภาพ |
| `/api/storage` | GET | สถานะที่เก็บ |
| `/api/storage/sync` | POST | ดันขึ้นคลาวด์ |

## คีย์ภาพเพิ่มเติม (ไม่บังคับ)

```bash
PEXELS_API_KEY=...
PIXABAY_API_KEY=...
UNSPLASH_ACCESS_KEY=...
```

- ถ้าไม่ตั้ง ระบบยังใช้งานได้ด้วย Openverse + Wikimedia Commons
- ระบบเลือกเฉพาะภาพที่อนุญาตให้ใช้เชิงพาณิชย์/ดัดแปลง (สำหรับ Openverse) และกรอง Wikimedia ที่มีเงื่อนไข NC/ND/SA ออก
- วิดีโอจะแสดง **เครดิตภาพ** ในฉากท้ายและในหน้าเว็บ

## ข้อจำกัดที่สำคัญ (โปร่งใส)

- **การเรียนรู้ต้องให้เซิร์ฟเวอร์ออนไลน์**: Render แผนฟรีจะหลับเมื่อไม่มีคนใช้ ทำให้การเรียนรู้ตามเวลาไม่ต่อเนื่อง 100%
- **พื้นที่เก็บข้อมูลไม่ถาวรบนแผนฟรี**: `data/` และ `media/` หายเมื่อรีสตาร์ท/รีดีพลอย ต้องใช้ persistent disk หรือฐานข้อมูลภายนอก (เช่น Supabase/Postgres) เพื่อเก็บถาวรจริง
- **คุณภาพการสรุปแบบสกัดข้อความ** ยังหยาบกว่าการสรุปด้วย LLM และภาษาไทยอาจตัดประโยคไม่สมบูรณ์ในบางกรณี
- **ไม่ใช่ AI สร้างวิดีโอแบบ generative**: เป็นการประกอบภาพนิ่ง + ข้อความ + เสียงบรรยาย ไม่ใช่วิดีโอเคลื่อนไหวจากโมเดลวิดีโอ
- **คุณภาพ/ความเกี่ยวข้องของภาพ** ขึ้นกับผลค้นหาจากแหล่งฟรี; คำค้นภาษาอังกฤษจะให้ผลดีกว่า
- **เวลาเรนเดอร์วิดีโอ** ขึ้นกับความยาวคลิปและทรัพยากรเซิร์ฟเวอร์ โดยเฉพาะ Render แผนฟรี (CPU ต่ำ)
- **ลิขสิทธิ์**: แม้ภาพจะมาจากแหล่งฟรี แต่เงื่อนไขแต่ละภาพต่างกัน ระบบกรองและใส่เครดิตให้ แต่ผู้ใช้ควรตรวจสอบก่อนนำไปใช้เชิงพาณิชย์
- **“เรียนรู้/พัฒนาเอง”** คือการสะสมความรู้/ความจำ ไม่ใช่การแก้โค้ดหรือปรับโมเดลของตัวเองโดยอัตโนมัติ
- **การคุมอุปกรณ์/เครื่องจักรจริง** ต้องเชื่อมผ่านเครื่องมือ/บริการภายนอก (เช่น Home Assistant, MQTT, local companion) พร้อมสิทธิ์และการยืนยัน
- ดูแผนพัฒนาต่อและช่องว่างที่เหลือได้ที่ `ROADMAP.md`

## โครงสร้างไฟล์

- `index.html` — หน้าเว็บ + ลูป Agent + คลังความรู้ + ตัวสร้างวิดีโอฝั่ง client
- `app.py` — เซิร์ฟเวอร์: หน้าเว็บ, TTS, ค้นเว็บ/อ่านเว็บ, ความจำ, การเรียนรู้, คลังความรู้, ค้นภาพ, เรนเดอร์วิดีโอ
- `ROADMAP.md` — แผนพัฒนาและช่องว่างที่ยังต้องเติม
- `fonts/` — ฟอนต์ Noto Sans Thai (Regular/Bold) สำหรับข้อความในวิดีโอ
- `data/memory.json` — ความจำสะสม (สร้างอัตโนมัติ)
- `data/knowledge.json` — คลังความรู้ (สร้างอัตโนมัติ)
- `data/learning.json` — สถานะ/การตั้งค่าการเรียนรู้ (สร้างอัตโนมัติ)
- `media/` — ไฟล์วิดีโอที่สร้าง (สร้างอัตโนมัติ)
- `libs/` — ไลบรารีอ่านไฟล์ฝั่งเบราว์เซอร์
- `requirements.txt` — แพ็กเกจ Python
- `.gitignore` — กันไม่ให้อัปโหลดข้อมูลส่วนตัว/ไฟล์ที่สร้างขึ้น

## การ deploy บน Render

- **Build Command**: `pip install -r requirements.txt`
- **Start Command**: `python app.py` (`app.py` มี `main()` ที่เปิด HTTP server จริงบน `$PORT` และเริ่ม autonomous mind ตาม `AUTONOMOUS_THINKING`)
- **Instance Type**: Free
- หลัง deploy เปิด URL ของบริการ แล้วตั้งค่าคีย์ AI ในแอป
- ไม่ต้องตั้งค่า `PORT` เอง (Render กำหนดให้ และ `app.py` รองรับอยู่แล้ว)
- หากต้องการคีย์ภาพ/LLM เพิ่ม ให้ใส่ใน Environment ของ Render ตามข้อด้านบน

> หมายเหตุ: อย่าอัปโหลดไฟล์ที่มีคีย์ API ขึ้น GitHub สาธารณะ

## ระบบความทรงจำและการเรียนรู้ต่อเนื่อง (COMPLETE21)
- แยก 2 ชั้นความจำ: ความจำระยะสั้นของบทสนทนา + ความจำถาวรใน self-brain
- 7 แผนกการเรียนรู้: ข่าว / เทคโนโลยี / กฎหมาย / ความปลอดภัย / การเขียน / คุณภาพระบบ / ความรู้ทั่วไป / ผลิตภัณฑ์
- บันทึกผลการประเมินตนเองและรอบการเรียนรู้แบบติดตามได้ (track)
- รอบการค้นพบหัวข้อใหม่จาก Self-Expanding Frontier ด้วยหลักฐานสาธารณะ

## การพัฒนาภายใน (Inner Development)
- วิเคราะห์ช่องว่าง 3 ระดับ: ความรู้/ทักษะ/พฤติกรรม/ความปลอดภัย/คุณภาพ/ประสบการณ์ผู้ใช้
- ใช้หลักฐานจากการรันจริง ประเมินผล แล้วบันทึกบทเรียนลง self-brain เพื่อปรับรอบถัดไป
- รวบรวมบทเรียนและข้อเสนอพัฒนาที่ตรวจสอบได้จากรอบการเรียนรู้

## ภาษาและการแปล (COMPLETE21)
- รองรับ 26 ภาษา ตรวจจับภาษา/แปลข้อความ/อ่านออกเสียง/ปรับสำนวน/สรุปเนื้อหา
- `/api/lang/detect` ตรวจจับภาษาโดยไม่ต้องพึ่งคีย์ภายนอก และมี fallback เมื่อไม่แน่นอน
- `/api/translate` ใช้ MyMemory (บริการสาธารณะ) หรือ LLM เมื่อมีคีย์ พร้อม fallback ที่ซื่อสัตย์
- Agent tools: translate_text(text,target,source), detect_language(text)
- คำสั่งในแชท: แปล ... / translate ...

## ปรับสำนวนและขัดเกลาข้อความ (COMPLETE21)
- โหมด craft 18 แบบ: เป็นทางการ / เป็นกันเอง / กระชับ / ละเอียด / วิชาการ / สร้างสรรค์ ฯลฯ
- `/api/text/polish` ปรับสำนวนด้วย LLM เมื่อพร้อม หรือ heuristic ในเครื่องเมื่อไม่มีคีย์
- Agent tool polish_text(text,lang) + คำสั่งในแชท: ขัดเกลา ... / ปรับสำนวน ...

## เสียงพากย์ภาษาไทย (COMPLETE21)
- เลือกเสียงไทย PremwadeeNeural (ชัดเจนและเป็นธรรมชาติ)
- pitch 0Hz, rate ปรับได้ 1.0x, ช่วงความเร็ว -10..+15%
- ตัดประโยคยาวด้วยขนาด <=1200 ตัวอักษร เพื่อลดการขาดตอนของเสียง (~140ms ต่อช่วง)
- รองรับทั้งเสียงสนทนาและการอ่านหนังสือ

## Self-critique + Feedback (COMPLETE22)
- วิจารณ์ตนเองและรับ feedback เพื่อปรับเกณฑ์คุณภาพ (ไม่หลอกว่าผ่านเมื่อ score<0.75)
- จด notes จากข้อเสนอของผู้ใช้และนำไปปรับพฤติกรรมในรอบถัดไปแบบตรวจสอบได้

## Cartoon Video & Live Job Status (v24)
- Chat request such as `จัดวิดีโอการ์ตูนแนวซึ้ง ๆ ให้เลยครับ` now starts a real render job immediately via `/api/ask` -> `POST /api/video` -> `create_video_job`; no "wait a moment" reply with no work.
- `cartoon_studio.py`: in-house storybook cartoon renderer (Pillow, Thai-capable captions) with a heartwarming 4-scene script, warm sky/hills/home/characters and per-scene variation. Not diffusion; no external model weights.
- Live status: the chat UI shows a floating progress card polling `GET /api/video/status?id=<job_id>` (stages + percentage + MP4 download link). The Video dialog also works now (it posts to `/api/video`).
- Other in-house compositing: `image_compositor.py` (Photoshop-like multi-source layers, blend modes, opacity, gradient/vignette/text) and `own_image_lab.py` (fresh seed per run, prompt motifs).

## Autonomous Visual Designer (v25)
- `visual_designer.py`: real in-house design loop `analyze_brief` -> `render_plan` -> `critique_image` -> `_repair` -> `learn`. Every image is scored on measured contrast, dynamic range, balance, edge detail, colour richness, rule-of-thirds focal alignment and novelty vs recent runs; weak candidates get targeted repair and the best is kept.
- Scored outcomes update `data/visual_design_lessons.json` and `data/visual_design_history.json` (softmax preference weights + exploration epsilon). This is genuine local learning from real outputs, not a static template.
- `own_image_lab.py` now uses this engine by default (`legacy=True` keeps the old 12-module pipeline), fixing a missing `import re` that previously caused `NameError` in `parse_prompt`.
- `cartoon_studio.py` now uses a topic-aware 4-beat storyboard with a different setting/camera/light per scene, instead of stamping one fixed hills-and-house drawing.
- Honest scope: algorithmic illustration and compositing in-house (Pillow), NOT diffusion/photoreal and NOT external model weights.

## Honest capability boundary & real-photo mode (v25.1)
- On this local machine: GTX 750 2 GB (~1.5 GB free VRAM), no PyTorch/diffusers/ONNX runtime, no image-model weights, no image-provider API keys. True photoreal generation from scratch is **not feasible here** and not feasible on Render free CPU tiers.
- What IS available now without any key: `real_photo.py` searches Openverse / Wikimedia Commons for **real licensed photographs** (Thai -> English query translation + keyword broadening), verifies/normalises the image, saves attribution manifest, and labels it honestly as *found real photography, not generated*. Trigger with `ภาพถ่ายจริง ...` / `real photo ...` in chat or `mode="photo"` on `/api/image/studio/generate`.
- To add genuine diffusion/photoreal *generation*, you must supply an external image provider/GPU environment via env vars; we will not fabricate weights or pretend algorithmic illustration is diffusion.

## Gemini Nano Banana image generation & editing (v26)
How the "AI Banana" class of tools works: they call a **native multimodal image model** hosted on a GPU/cloud (Google Gemini Nano Banana family, e.g. `gemini-nano-banana-3`), not a Pillow-style in-house drawing script. The model accepts text + reference image(s) in one request and returns generated/edited image bytes, with support for multi-turn editing (`previous_interaction_id`), alpha transparency, layer decomposition, upscaling and Search grounding. Images carry Google SynthID watermark.

Zyphere now ships `nano_banana.py`, an env-driven adapter to the official REST endpoint `https://generativelanguage.googleapis.com/v1beta/interactions` (`Api-Revision: 2026-05-20`):
- Set `GEMINI_API_KEY` **only in the Environment** (local env or Render Dashboard → Environment); optional `GEMINI_IMAGE_MODEL` (default `gemini-nano-banana-3`). No key is stored in code or committed files; API errors are redacted.
- Once configured, `/api/ask` image generation and editing, `/api/image/studio/generate`, and `/api/image/edit` automatically use Gemini Nano Banana. The UI adds a **🖼️ ตัดต่อภาพ (Nano Banana)** modal to upload an image, edit it by prompt, download, and continue editing statefully.
- Honest labeling: responses report `engine=gemini_nano_banana`, `provider=Google Gemini API`, `synthid_watermark=true`, `in_house=false`. Without the key, the server truthfully reports it is unconfigured and falls back to clearly labeled in-house algorithmic design / real licensed photo search — never pretending to be diffusion or Photoshop.
- Endpoints: `GET /api/nano-banana/status`, `POST /api/image/edit` (`prompt`, `image` as data URL / base64 / `/media/...` / http URL, `previous_interaction_id`, `aspect_ratio`, `image_size`, `background`, `layers`, `use_search`).

## `zyphere <url>` command (v26.1)
Type `zyphere https://...` in chat (e.g. `zyphere https://www.facebook.com/reel/4868626553407839`) to:
1. Fetch **publicly available** page metadata (OG title/description/image via a bounded HTML parser — safe on large pages), decode HTML/Thai entities honestly.
2. Build a reel-style short script from **only what was actually read**; report explicitly that Zyphere did not watch the video or hear its audio.
3. Automatically start a real 24-second summary video job (`create_video_job`, news/reel style, Thai narration + real stock photo credits + MP4) and return `video_job_id` / `status_url` so the UI shows live progress and a download link.
4. Append `แค่สรุป` or `summary only` to get text/script without starting a video job.

Limitation: Facebook/Instagram/TikTok can block full media or login-wall content; in that case Zyphere reports exactly what metadata was available instead of inventing clip content. It never copies the source video or its audio.
