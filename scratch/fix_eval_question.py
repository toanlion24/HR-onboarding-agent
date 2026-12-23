from pathlib import Path

p = Path("app/rag/graph_retrieval.py")
content = p.read_text(encoding="utf-8").replace("\r\n", "\n")

old_plan = """        eval_question = (
            plan.query
            if hasattr(plan, "query") and plan.query
            else " ".join(r.query for r in requirements)
        )"""

new_plan = """        eval_question = (
            query_or_plan
            if isinstance(query_or_plan, str)
            else (
                getattr(query_or_plan, "query", "")
                or " ".join(r.query for r in requirements)
            )
        )"""

assert old_plan in content, "old_plan not found"
content = content.replace(old_plan, new_plan)
p.write_text(content, encoding="utf-8")
print("Fixed eval_question successfully!")
