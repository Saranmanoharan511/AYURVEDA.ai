"""Verification test for the patient-name resolution + last-visit fixes."""
import sys, json, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.session import SessionLocal
from app.services.ai_orchestrator import AIOrchestrator
from app.schemas.ai import ChatRequest

DOCTOR_ID = "b06e6da5-8189-4a8f-bd0b-3d83322a83d6"
USER_ID = "4a980e9c-4618-4045-8b8e-ff83f8170e1f"

QUESTIONS = [
    "How many appointments does Hodor have in total?",
    "What was Saran's blood pressure and pulse at his last visit?",
    "Show me patients from Banglore",
    "Which patient complained of knee pain and when is the appointment?",
    "How many appointments does Saran have in the MORNING session vs AFTERNOON?",
]

# Two-turn follow-up: verify history injection still works and garbage
# candidates ("Banglore") are not injected.
FOLLOWUP_TURNS = [
    ("Tell me about patient AYU-000001",
     "and what about his appointments?"),
]


def run(db, q, history=None):
    t0 = time.time()
    orch = AIOrchestrator(db)
    req = ChatRequest(
        message=q,
        context={"doctor_id": DOCTOR_ID, "user_id": USER_ID},
        history=history or [],
    )
    resp = orch.chat(req)
    tools = [t.tool_name for t in (resp.tool_executions or [])]
    sqls = []
    for t in (resp.tool_executions or []):
        out = t.output_data or {}
        if isinstance(out, dict) and out.get("executed_sql"):
            sqls.append(out["executed_sql"])
    print(f"--- tools: {tools} | {time.time()-t0:.1f}s")
    for s in sqls:
        print(f"SQL> {s}")
    print(f"ANSWER> {resp.response[:1000]}")


def main():
    db = SessionLocal()
    try:
        for i, q in enumerate(QUESTIONS, 1):
            print(f"\n{'='*70}\nQ{i}: {q}", flush=True)
            try:
                run(db, q)
            except Exception as e:
                print(f"!!! ERROR: {e}")

        for u1, u2 in FOLLOWUP_TURNS:
            print(f"\n{'='*70}\nTURN1: {u1}", flush=True)
            try:
                run(db, u1)
            except Exception as e:
                print(f"!!! ERROR turn1: {e}")
                continue
            hist = [
                {"role": "user", "content": u1},
                {"role": "assistant", "content": "Here is the patient info for AYU-000001."},
            ]
            print(f"\nTURN2 (follow-up): {u2}", flush=True)
            try:
                run(db, u2, history=hist)
            except Exception as e:
                print(f"!!! ERROR turn2: {e}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
