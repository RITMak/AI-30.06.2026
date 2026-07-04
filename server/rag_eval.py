"""
RAG Evaluation — прогон 10 вопросов, сравнение без RAG vs с RAG.
Использует ту же LLM, что в чате (settings.json).
Требует: embed_server :9090 (запущенный)
"""
import sys
import os
import json
from datetime import datetime

# ── fix Windows cp1251 encoding ──
if sys.stdout.encoding == "cp1251":
    sys.stdout.reconfigure(encoding="utf-8")

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from rag_agent import ask_no_rag, ask_with_rag, ask_grade

QUESTIONS_FILE = os.path.join(SCRIPT_DIR, "test_questions.json")
OUTPUT_DIR = os.path.join(SCRIPT_DIR, "outputs")
os.makedirs(OUTPUT_DIR, exist_ok=True)


__all__ = ["load_questions", "grade_answer", "QUESTIONS_FILE", "OUTPUT_DIR"]


def load_questions():
    with open(QUESTIONS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def grade_answer(answer, expected):
    """LLM-ассессор: оценка ответа exact / partial / miss"""
    g = ask_grade(expected, answer)
    if g == "exact":
        return "✅ exact"
    if g == "partial":
        return "🟡 partial"
    return "❌ miss"


def run_eval():
    questions = load_questions()
    s = _load_settings()
    print("=" * 90)
    print(f"  RAG EVALUATION — {s.get('provider','?')} / {s.get('model','?')}")
    print(f"  Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"  Questions: {len(questions)}")
    print("=" * 90)
    print()

    results = []

    for q in questions:
        qid = q["id"]
        question = q["question"]
        expected = q["expected"]

        print(f"[{qid}] {question}")
        print(f"      Ожидание: {expected}")

        # --- Без RAG ---
        print("      → Без RAG...", end=" ", flush=True)
        try:
            r1 = ask_no_rag(question)
            resp_no_rag = r1.get("response", "")
        except Exception as e:
            resp_no_rag = f"ERROR: {e}"
        print("OK")

        # --- С RAG ---
        print("      → С RAG...", end=" ", flush=True)
        try:
            r2 = ask_with_rag(question)
            resp_with_rag = r2.get("response", "")
            sources = r2.get("sources", [])
        except Exception as e:
            resp_with_rag = f"ERROR: {e}"
            sources = []
        print("OK")

        grade_no = grade_answer(resp_no_rag, expected)
        grade_with = grade_answer(resp_with_rag, expected)

        results.append({
            "id": qid,
            "question": question,
            "expected": expected,
            "no_rag": resp_no_rag,
            "no_rag_grade": grade_no,
            "with_rag": resp_with_rag,
            "with_rag_grade": grade_with,
            "sources": sources,
        })

        print(f"      📛 Без RAG: {grade_no}")
        print(f"      📚 С RAG:   {grade_with}")
        print()

    # ── итоговая таблица ──
    print("=" * 90)
    print("  ТАБЛИЦА СРАВНЕНИЯ")
    print("=" * 90)
    print(f"{'#':>2} | {'Вопрос':<40} | {'Ожидание':<30} | {'Без RAG':<10} | {'С RAG':<10}")
    print("-" * 90)
    for r in results:
        q_short = r["question"][:38] + ".." if len(r["question"]) > 40 else r["question"]
        e_short = r["expected"][:28] + ".." if len(r["expected"]) > 30 else r["expected"]
        print(f"{r['id']:>2} | {q_short:<40} | {e_short:<30} | {r['no_rag_grade']:<10} | {r['with_rag_grade']:<10}")

    # ── статистика ──
    print()
    exact_no = sum(1 for r in results if r["no_rag_grade"] == "✅ exact")
    partial_no = sum(1 for r in results if r["no_rag_grade"] == "🟡 partial")
    miss_no = sum(1 for r in results if r["no_rag_grade"] == "❌ miss")

    exact_with = sum(1 for r in results if r["with_rag_grade"] == "✅ exact")
    partial_with = sum(1 for r in results if r["with_rag_grade"] == "🟡 partial")
    miss_with = sum(1 for r in results if r["with_rag_grade"] == "❌ miss")

    print("=" * 90)
    print(f"  ИТОГ:")
    print(f"  Без RAG:  ✅ exact={exact_no}  🟡 partial={partial_no}  ❌ miss={miss_no}")
    print(f"  С RAG:    ✅ exact={exact_with}  🟡 partial={partial_with}  ❌ miss={miss_with}")
    print("=" * 90)

    # ── сохраняем отчёт ──
    report = {
        "date": datetime.now().isoformat(),
        "provider": s.get("provider", "?"),
        "model": s.get("model", "?"),
        "total": len(questions),
        "stats": {
            "no_rag": {"exact": exact_no, "partial": partial_no, "miss": miss_no},
            "with_rag": {"exact": exact_with, "partial": partial_with, "miss": miss_with},
        },
        "results": results,
    }

    report_path = os.path.join(OUTPUT_DIR, "rag_comparison.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"\n  Отчёт сохранён: {report_path}")
    print("=" * 90)


def _load_settings():
    s = {}
    sf = os.path.join(SCRIPT_DIR, "data", "settings.json")
    if os.path.exists(sf):
        with open(sf, "r", encoding="utf-8") as f:
            s = json.load(f)
    return s


if __name__ == "__main__":
    run_eval()