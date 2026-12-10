"""RAG pipeline test - 10 questions through AIOrchestrator + direct
retrieve_hybrid diagnostics, against the real DB + Bedrock."""
import sys, json, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.session import SessionLocal
from app.services.ai_orchestrator import AIOrchestrator
from app.services.rag_tool import RAGTool
from app.schemas.ai import ChatRequest

DOCTOR_ID = "b06e6da5-8189-4a8f-bd0b-3d83322a83d6"
USER_ID = "4a980e9c-4618-4045-8b8e-ff83f8170e1f"

QUESTIONS = [
    "What was the chief complaint noted in Saran's joint pain report?",
    "What was the clinical impression or diagnosis in the report?",
    "What dosha imbalance (vikriti) was identified in the assessment?",
    "What internal medicines were prescribed in the report?",
    "What external therapies were recommended in the report?",
    "What foods should the patient prefer and avoid according to the report?",
    "What was the agni status and was ama present?",
    "What did the knee joint examination show?",
    "When is the follow-up review scheduled?",
    "What was the hemoglobin level mentioned in the report?",
]


def diag_retrieval(db, q):
    """Direct hybrid retrieval diagnostics (doctor scope)."""
    try:
        rag = RAGTool(db)
        resp = rag.retrieve_hybrid(q, doctor_id=DOCTOR_ID, top_k=5)
        parts = []
        for c in resp.chunks:
            idx = '?'
            # chunk_id -> index unknown here; show similarity + snippet
            parts.append(f"sim={c['similarity']:.3f} rrf={c.get('rrf_score',0):.4f} vec={c.get('vector_rank')} kw={c.get('keyword_rank')} :: {c['chunk_text'][:80]!r}")
        return parts
    except Exception as e:
        return [f"RETRIEVAL ERROR: {e}"]


def main():
    db = SessionLocal()
    try:
        for i, q in enumerate(QUESTIONS, 1):
            print(f"\n{'='*70}\nQ{i}: {q}", flush=True)
            print("--- RETRIEVAL DIAG ---")
            for p in diag_retrieval(db, q):
                print("  ", p)
            t0 = time.time()
            try:
                orch = AIOrchestrator(db)
                req = ChatRequest(
                    message=q,
                    context={"doctor_id": DOCTOR_ID, "user_id": USER_ID},
                    history=[],
                )
                resp = orch.chat(req)
                tools = [t.tool_name for t in (resp.tool_executions or [])]
                print(f"--- tools: {tools} | {time.time()-t0:.1f}s")
                print(f"ANSWER> {resp.response[:1100]}")
                if resp.sources:
                    print(f"SOURCES> {json.dumps(resp.sources, default=str)[:300]}")
            except Exception as e:
                print(f"!!! ERROR: {e}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
