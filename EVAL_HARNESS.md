# Eval Harness — วัดความฉลาดแบบซื่อสัตย์ (ไม่ใช่ IQ หลอก)

`IQ 125000` วัดจริงไม่ได้สำหรับ AI ระบบนี้เลยใช้ **Capability Score 0–1000** ที่ตรวจซ้ำได้แทน

## รัน

```http
POST /api/eval/run
{"include_llm": false}
```

ดูผลล่าสุด:
```text
GET /api/eval/status
```

## สิ่งที่ทดสอบ (deterministic)
- import โมดูลหลัก
- safety block เคสอันตราย
- story directive ต้อง generic (ไม่หลุดโครงนิทานเก่า)
- autonomous self-seed เมื่อไม่มีเป้าหมาย
- autonomous เรียนรู้จากคำถามแชท
- one-shot planner คืนจำนวนหน้าตรง
- one-shot job/status API shape
- multi-agent offline solve
- reasoning มี confidence+critique
- knowledge dedupe

## ผลลัพธ์
คืน `capability_score`, `percent`, `passed/total`, และรายละเอียดรายข้อ (`tests[]`) เพื่อดูว่าตกที่อะไรแล้วแก้ต่อได้ตรงจุด
