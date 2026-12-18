# RescueMesh — Autonomous Multi-Agent Emergency Response

## Setup
```bash
python -m venv .venv 
.venv\Scripts\activate
pip install -r requirements.txt
pytest
```

## Running the System
- **Interactive UI (Streamlit):** `streamlit run ui/app.py` (see [docs/DEMO.md](docs/DEMO.md) and [docs/UI_DEMO.md](docs/UI_DEMO.md)).
- **FastAPI Backend:** `uvicorn backend.main:app --reload` (endpoints documented in [docs/BACKEND.md](docs/BACKEND.md)).
- **30-Seed Experiments & Ablation:** `python scripts/run_experiments.py --scenario all --seeds 30` (outputs to `data/results/` and [docs/results.md](docs/results.md)).
- **Note on Simulation Engine:** `RescueModel` in `simulation/model.py` is a lightweight custom discrete-step simulation engine inspired by AgentPy's model/agent lifecycle (no external `agentpy` dependency required).

## Interfaces المتفق عليها (ممنوع تتغير بدون إعلام الكل)
| الملف | اللي بيتثبت |
|---|---|
| `communication/message.py` | `Message` + قائمة `Performative` |
| `communication/bus.py` | `send / broadcast / read_inbox / register` |
| `agents/base_agent.py` | `perceive / reason / decide / act / send / explain` |
| `environment/city_graph.py` | `travel_time / shortest_path / set_weight / close_edge / open_edge` |
| `communication/negotiation.py` | دوال Utility / AwardScore / HospitalScore / Preemption |
| `simulation/metrics.py` | `on_*` hooks (الوكلاء بينادوها، مش بيحسبوا metrics بنفسهم) |
| Report dict | `{location, type, severity(1-4), victims}` |

## Ownership
| المحور | الملفات | عدد |
|---|---|---|
| Core & Architecture | `agents/base_agent.py`, `simulation/model.py`, `backend/*` | 2 |
| Environment & Traffic | `environment/*`, `agents/traffic_agent.py` | 2 |
| Incident Agent | `agents/incident_agent.py` | 1 |
| Ambulance Agent | `agents/ambulance_agent.py`, `planning/routing.py` | 2 |
| Hospital Agent | `agents/hospital_agent.py` | 1 |
| Communication & Negotiation | `communication/*` | 1 |
| UI | `ui/app.py` | 2 |
| Experiments & Report | `simulation/scenarios.py`, `simulation/metrics.py`, `baseline/*` | 1 |

## Git workflow
- `main` محمي: ممنوع push مباشر. كل حد يشتغل على branch: `feature/<axis>-<name>`.
- Pull Request + مراجعة واحدة على الأقل قبل الدمج.
- كل حد يكتب unit tests لجزئه في `tests/`.
- تعديل أي Interface = Issue الأول وإعلام الكل.

## ترتيب البناء (من الدوكيومنت)
1. الأساس: BaseAgent + Bus + CityGraph (موجودين كـ skeleton)
2. الوكلاء الأربعة
3. Contract Net + Replanning + تفاوض المستشفيات
4. الواجهة  5. التجارب  6. التقرير

---
## Wave 0 (DONE) - ما اتعمل قبل توزيع التاسكات
- `communication/schemas.py`: حقول `content` لكل Performative. الـ Bus بيرفض أي رسالة غلط (`bus.strict`). الجدول في `docs/MESSAGE_SCHEMAS.md`.
- `CityGraph`: مدينة grid متصلة دايمًا + `eta_norm`, `nodes_within`, `nodes_data`, `edges_data`.
- `RescueModel` READ API للـ UI: `snapshot()`, `messages(...)`, `explanations()`, `agent(id)`, `due_events()`.
- الوكلاء بيعدوا `agent.last_decision` (نص بسيط) لشاشة Decision Explanation.
- `tests/stubs.py`: `make_model`, `fake_cfp`, `fake_propose` علشان كل واحد يختبر وكيله لوحده.

### قواعد الشغل
1. الـ UI يقرأ من `model.snapshot()` و`model.messages()` بس، ما يدخلش جوه الوكلاء.
2. أي رسالة تتبعت لازم تطابق `schemas.py`. محتاج حقل جديد؟ افتح Issue وعدّل الـ schema في نفس الـ PR.
3. الوكلاء يحدّثوا `self.state["status"]` وباقي حقول الـ snapshot (ambulance: status/task/route/eta - hospital: free/reserved/occupied/congestion - incident: status).
4. الـ Metrics تتسجل عن طريق `model.metrics.on_*` بس.
5. `pytest` لازم يعدي قبل أي PR.

---
## تشغيل الـ UI (Running the UI)

```bash
.venv\Scripts\activate
streamlit run ui/app.py
```

**الشريط الجانبي (Sidebar):**
| العنصر | وظيفته |
|---|---|
| Scenario / Reset | اختيار السيناريو (S1 إلى S6) وإعادة بدء المحاكاة |
| Step | تقدّم خطوة واحدة |
| Run N steps + Speed | تشغيل N خطوة مع تأخير قابل للضبط بين كل خطوة |
| Events | إغلاق طريق / رفع زحام (بيشتغل تلقائيًا أول ما يتضاف `model.inject_event`) |
| Replay | slider للرجوع لأي خطوة قديمة |
| Use fake data | اختبار الخريطة ببيانات وهمية من `ui/fake_data.py` من غير الـ model |

**التابات:**
- **Map**: شريط KPIs، خريطة حية (الطرق بلون الزحام، المقفول رمادي متقطع، المستشفيات صليب، الحوادث نجوم بحجم الخطورة، الإسعاف مثلثات بلون الحالة)، وجدول الإسعاف.
- **Log / Explain / Report / Results**: مسؤولية U2.

**ملفات الـ UI:** `app.py` و`map_view.py` و`controls_view.py` و`fake_data.py` (U1)، و`log_view.py` و`explain_view.py` و`report_form.py` و`results_view.py` (U2). الـ UI بيقرأ من `snapshot()` و`messages()` و`explanations()` بس.