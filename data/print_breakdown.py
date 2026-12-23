"""Show review coverage; never label heuristic results as system accuracy."""
import json
from pathlib import Path


if __name__=='__main__':
    report=json.loads(Path('data/graph_optimization/answer_review_report.json').read_text(encoding='utf-8'))
    print(json.dumps({'status':report['status'],'metrics':report['metrics']},ensure_ascii=False,indent=2))
