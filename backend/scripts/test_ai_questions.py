"""Ad-hoc AI chat pipeline test - runs questions through AIOrchestrator.chat
against the real DB + Bedrock, same path as POST /api/v1/ai/chat."""
import sys, json, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.session import SessionLocal
from app.services.ai_orchestrator import AIOrchestrator
from app.schemas.ai import ChatRequest

DOCTOR_ID = "b06e6da5-8189-4a8f-bd0b-3d83322a83d6"
USER_ID = "4a980e9c-4618-4045-8b8e-ff83f8170e1f"

QUESTIONS = [
    "How many patients do I have?",
    "Which patient complained of knee pain and when is the appointment?",
    "What was Saran's blood pressure and pulse at his last visit?",
    "How many appointments does Hodor have in total?",
    "What panchakarma procedures were recommended for Saran?",
    "What did the nadi pariksha show at AYU-000001's last visit?",
    "Show me patients from Banglore",
    "How many consultations are currently in WAITING_FOR_CONSULTATION status?",
    "What is the prakriti of patient AYU-000002?",
    "List all medicines prescribed to AYU-000001",
]

def main():
    db = SessionLocal()
    try:
        for i, q in enumerate(QUESTIONS, 1):
            t0 = time.time()
            print(f"\n{'='*70}\nQ{i}: {q}", flush=True)
            try:
                orch = AIOrchestrator(db)
                req = ChatRequest(
                    message=q,
                    context={"doctor_id": DOCTOR_ID, "user_id": USER_ID},
                    history=[],
                )
                resp = orch.chat(req)
                tools = [t.tool_name for t in (resp.tool_executions or [])]
                sqls = []
                for t in (resp.tool_executions or []):
                    out = t.output_data or {}
                    if isinstance(out, dict) and out.get("executed_sql"):
                        sqls.append(out["executed_sql"])
                print(f"--- tools: {tools} | {time.time()-t0:.1f}s | clarify={resp.requires_clarification}")
                for s in sqls:
                    print(f"SQL> {s}")
                print(f"ANSWER> {resp.response[:1200]}")
                if resp.sources:
                    print(f"SOURCES> {json.dumps(resp.sources, default=str)[:400]}")
            except Exception as e:
                print(f"!!! ERROR after {time.time()-t0:.1f}s: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    main()
