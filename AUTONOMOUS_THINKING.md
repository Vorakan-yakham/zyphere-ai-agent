# Systems that think on their own — สรุปวิธีเขียนโค้ดให้ Zyphere "คิดเองเป็น"

คำตอบสั้น ๆ: **อย่าเขียนแค่ `if user_prompt: answer()` — ให้เขียน loop ที่ system เป็นฝ่ายตั้งคำถามกับตัวเองก่อน**

```text
OBSERVE → WONDER → PRIORITISE → THINK → CRITIQUE → REFLECT → LEARN → REPEAT
```

โค้ดจริงอยู่ใน `autonomous_thinking.py` (`AutonomousMind`) และต่อเข้ากับของเดิมแล้ว:

| ขั้น | สิ่งที่เขียน | ไฟล์/ฟังก์ชัน |
|---|---|---|
| OBSERVE | อ่านเป้าหมาย, watchlist, knowledge gap, curiosity, feedback | `_zy_autonomous_observe()` ใน `app.py` |
| WONDER | แปลงสิ่งที่สังเกตได้เป็นคำถาม (ไม่ต้องมีคนถาม) | `AutonomousMind._candidates()` |
| PRIORITISE | ให้คะแนนตามความสำคัญ/ความไม่แน่นอน และลดคะแนนเรื่องที่เพิ่งคิดไป | `_topic_key()` + `_seen` |
| THINK | เรียก multi-agent 6 บทบาทจริง | `MultiAgentSystem.solve()` |
| CRITIQUE | ระบบโจมตีคำตอบตัวเอง | `AdvancedReasoningEngine.critique()` |
| REFLECT | ตัดสินใจว่าคำตอบผ่านเกณฑ์ไหม + สิ่งที่ยังต้องตรวจ | `reflection` ใน `cycle()` |
| LEARN | ถ้าผ่านเกณฑ์ → เขียนกลับเข้า knowledge base (dedupe ตาม topic) | `learn_fn` → `add_knowledge()` |
| REPEAT | daemon thread แบบมี interval/budget guard | `start()` / `run()` / `stop()` |

## หลักการเขียนให้ "คิดเองได้" จริง (ไม่ใช่แค่ตอบเก่ง)

1. **มี state ที่ระบบอ่านเองได้** — เป้าหมาย/ความรู้/สิ่งที่ติดตามต้องอยู่ในไฟล์หรือ DB ไม่ใช่แค่ใน prompt
2. **มีตัวตั้งคำถาม (curiosity engine)** — สร้างคำถามจากช่องว่างระหว่าง "สิ่งที่รู้อยู่" กับ "สิ่งที่อยากรู้"
3. **มีลำดับชั้นความคิด** — Planner → Researcher → Analyst → Critic → Verifier → Synthesizer (มี `trace` ตรวจได้)
4. **มี self-critique ก่อนเชื่อตัวเอง** — ถ้า confidence ต่ำหรือ critique ต่ำ ให้เก็บเป็นคำถามเปิด รอรอบหน้า
5. **มี learning loop ที่เขียนกลับจริง** — ความคิดที่ผ่านการตรวจต้องกลับเข้า knowledge base มิเช่นนั้นจะ "คิดแล้วลืม"
6. **มี budget/safety guard** — interval, cycle limit, max questions, safety gate, LLM ปิดโดย default
7. **ไม่ฝังความลับ** — token/key อ่านจาก env เท่านั้น

## ตัวอย่างเรียกใช้ (code)

```python
from autonomous_thinking import AutonomousMind
from multi_agent import MultiAgentSystem
from advanced_reasoning import AdvancedReasoningEngine
from external_knowledge import ExternalKnowledge

mind = AutonomousMind(
    multi_agent=MultiAgentSystem(reasoning=AdvancedReasoningEngine(), knowledge=ExternalKnowledge()),
    reasoning=AdvancedReasoningEngine(),
    observe_fn=lambda: {"goals": [{"title": "เพิ่มยอดขาย", "steps": []}], "watch": [],
                        "knowledge_gaps": [], "curiosities": []},
    learn_fn=lambda entry: print("learn:", entry["topic"]),
)

# คิด 1 รอบแบบไม่รอคนถาม
result = mind.cycle()

# หรือเปิดให้คิดเองเรื่อย ๆ
mind.start()   # daemon thread, หยุดด้วย mind.stop()
```

## Environment (ไม่บังคับ)

```text
AUTONOMOUS_THINKING=1              # 0 = ปิด self-start (cycle() แบบ manual ยังใช้ได้)
AUTONOMOUS_INITIAL_DELAY_SEC=0     # เริ่มคิดทันทีที่ boot (default)
AUTONOMOUS_INTERVAL_SEC=120        # ความถี่ (lowest 30s)
AUTONOMOUS_MAX_CYCLES=0            # 0 = ไม่จำกัดรอบ
AUTONOMOUS_QUESTIONS_PER_CYCLE=3
AUTONOMOUS_SOURCES=knowledge,repo  # เพิ่ม web,academic,wikipedia ได้
AUTONOMOUS_USE_LLM=0               # 1 = ใช้ brain_ensemble เป็นครูคิด (อาจมีค่าใช้จ่าย)
AUTONOMOUS_CONFIDENCE_MIN=0.55
AUTONOMOUS_CRITIQUE_MIN=60
AUTONOMOUS_LEARN=1
```

## API

| Method | Endpoint | ตัวอย่าง body |
|---|---|---|
| GET | `/api/autonomous/status` | — |
| POST | `/api/autonomous/cycle` | `{"focus":null,"max_questions":2,"use_llm":false,"sources":["knowledge","repo"],"learn":true}` |
| POST | `/api/autonomous/trigger` | `{"topic":"พลังงานแสงอาทิตย์","question":"ควรเก็บพลังงานไหม","kind":"manual"}` |
| POST | `/api/autonomous/start` | `{}` |
| POST | `/api/autonomous/stop` | `{}` |

Tool orchestrator (`POST /api/tools/run`):

```json
{"tool":"autonomous_think","params":{"focus":"ควรปรับปรุงอะไรในระบบแนะนำการเรียน","use_llm":false,"learn":true}}
```

## สิ่งที่ได้จริง

- ไม่ต้องพิมพ์ prompt ก่อน — ระบบดูเป้าหมาย/ความรู้เดิมแล้วตั้งคำถามเอง
- ทุกความคิดมี `trace` + `confidence` + `critique_score`
- ความคิดที่ผ่านเกณฑ์จะถูกบันทึกกลับเข้า `data/knowledge.json` (แล้ว auto-backup ขึ้น GitHub ตามระบบเดิม)
- ถ้าไม่ผ่านเกณฑ์ จะกลายเป็น `open_questions` รอรอบถัดไป
- ปิด LLM ได้ → ทำงาน offline 100%


## โหมดเร็ว (ค่าเริ่มต้นใหม่)
- `AUTONOMOUS_INITIAL_DELAY_SEC=0` เริ่มคิดทันทีหลังบูต
- `AUTONOMOUS_INTERVAL_SEC=120` คิดทุก 2 นาที (ตั้งต่ำสุด 30 ได้)
- `AUTONOMOUS_QUESTIONS_PER_CYCLE=3` คิด/เรียนรู้ 3 หัวข้อต่อรอบ
- `AUTONOMOUS_DISCOVER_SEC=600` รีเฟรชหัวข้อจากเว็บทุก 10 นาที

> ปรับได้ผ่าน env vars โดยไม่ต้องแก้โค้ด; ถ้าเซิร์ฟเวอร์โหลดสูงให้เพิ่ม interval กลับขึ้น
