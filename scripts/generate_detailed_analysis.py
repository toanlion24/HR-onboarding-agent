"""Render reviewed/pending cases without treating unknown verdicts as failures."""
import json
from pathlib import Path
from scripts.review_protocol import ROOT,load_gold,review_binding


def render(report_path,answers_path,output):
    report=json.loads(Path(report_path).read_text(encoding='utf-8'))
    raw=json.loads(Path(answers_path).read_text(encoding='utf-8-sig'))
    gold,hashes=load_gold()
    if review_binding(Path(answers_path),gold,hashes,raw['cases'])!=report['binding']:
        raise ValueError('Stale report: answers, gold or source changed')
    answers={c['id']:c['answer'] for c in raw['cases']}
    lines=['Historical response review; not current system accuracy.',json.dumps(report['metrics']), '']
    for row in report['details']:
        state=row.get('verdict','PENDING').upper()
        lines.extend([f"[{state}] {row['id']}",f"Q: {row['question']}",
                      f"Answer: {answers[row['id']].get('answer','')}",
                      f"Note: {row['note']}",''])
    Path(output).write_text('\n'.join(lines),encoding='utf-8')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,default=ROOT/'data/graph_optimization/answer_review_report.json')
    parser.add_argument('--answers',type=Path,default=ROOT/'data/graph_optimization/all_60_answers_for_review.json')
    parser.add_argument('--output',type=Path,default=ROOT/'data/graph_optimization/detailed_analysis.txt')
    args=parser.parse_args();render(args.report,args.answers,args.output)
