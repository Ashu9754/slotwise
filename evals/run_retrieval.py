"""Compare retrieval modes on the golden questions."""
import json
from pathlib import Path

from app.ai.evals import recall_at, reciprocal_rank
from app.ai.retrieval import Index, chunk_markdown

HERE = Path(__file__).parent


# region: run
def main() -> None:
    chunks = chunk_markdown("help", (HERE / "help.md").read_text("utf-8"), org_id=1)
    index = Index(chunks)
    cases = json.loads((HERE / "questions.json").read_text("utf-8"))
    print(f"{len(chunks)} passages, {len(cases)} questions")
    for mode in ("keyword", "vector", "hybrid"):
        ranked = [[c.id for c in index.search(case["q"], org_id=1, mode=mode)]
                  for case in cases]
        wanted = [set(case["want"]) for case in cases]
        recall1 = sum(recall_at(1, r, w) for r, w in zip(ranked, wanted))
        recall4 = sum(recall_at(4, r, w) for r, w in zip(ranked, wanted))
        mrr = sum(reciprocal_rank(r, w) for r, w in zip(ranked, wanted))
        n = len(cases)
        print(f"{mode:8} recall@1 {recall1 / n:.2f}  "
              f"recall@4 {recall4 / n:.2f}  MRR {mrr / n:.2f}")
        for case, r, w in zip(cases, ranked, wanted):
            if not w <= set(r):
                print(f"         missed: {case['q']}")
# endregion


if __name__ == "__main__":
    main()
