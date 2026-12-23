"""Vẽ hình cho báo cáo từ dữ liệu thực nghiệm (không nhập số tay)."""
from pathlib import Path
import json
from math import sqrt

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).resolve().parents[3]
RUN = ROOT / 'data/rag_comparison'
FIG = Path(__file__).resolve().parent / 'figures'
FIG.mkdir(exist_ok=True)
plt.rcParams.update({'font.family': 'Liberation Serif', 'font.size': 10})

MODES = [('rag', 'RAG thuần', '#4C72B0'), ('graphrag', 'GraphRAG + BFS', '#DD8452'),
         ('graph_no_bfs', 'Graph tắt BFS', '#8C8C8C')]


def wilson(x, n, z=1.96):
    p = x / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def hits(run):
    out = {}
    for line in open(RUN / run / 'records.jsonl', encoding='utf-8'):
        x = json.loads(line)
        if x['kind'] == 'unsupported':
            continue
        out.setdefault(x['mode'], {})[x['id']] = (x['language'], bool(x['metrics']['exact_evidence_hit']))
    return out


def fig_recall():
    h = hits('retrieval_113_calibrated_20261215')
    groups = [('Tất cả (n=98)', None), ('Tiếng Anh (n=44)', 'en'), ('Tiếng Việt (n=54)', 'vi')]
    fig, ax = plt.subplots(figsize=(6.4, 3.3), dpi=200)
    w = 0.26
    for j, (mode, label, color) in enumerate(MODES):
        ys, lo, hi = [], [], []
        for _, lang in groups:
            vals = [v for (l, v) in h[mode].values() if lang is None or l == lang]
            x, n = sum(vals), len(vals)
            a, b = wilson(x, n)
            ys.append(100 * x / n); lo.append(max(0, 100 * (x / n - a))); hi.append(max(0, 100 * (b - x / n)))
        xs = [i + (j - 1) * w for i in range(len(groups))]
        ax.bar(xs, ys, w, label=label, color=color, yerr=[lo, hi], capsize=3,
               error_kw={'elinewidth': .8, 'ecolor': '#333333'})
        for xv, yv in zip(xs, ys):
            ax.text(xv, 101.5, f'{yv:.1f}'.replace('.', ','), ha='center', va='bottom', fontsize=7.5)
    ax.set_xticks(range(len(groups)), [g for g, _ in groups])
    ax.set_ylabel('Exact evidence recall (%)')
    ax.set_ylim(50, 108); ax.set_yticks(range(50, 101, 10))
    ax.spines[['top', 'right']].set_visible(False)
    ax.legend(loc='upper center', bbox_to_anchor=(0.5, 1.16), fontsize=8, frameon=False, ncol=3)
    fig.tight_layout()
    fig.savefig(FIG / 'recall_by_language.png'); fig.savefig(FIG / 'recall_by_language.pdf')
    plt.close(fig)


def fig_pipeline():
    fig, ax = plt.subplots(figsize=(6.5, 3.0), dpi=200)
    ax.set_xlim(0, 13); ax.set_ylim(0, 6); ax.axis('off')

    def box(x, y, w, t, c):
        ax.add_patch(FancyBboxPatch((x, y), w, .9, boxstyle='round,pad=0.05', fc=c, ec='#444444', lw=.7))
        ax.text(x + w / 2, y + .45, t, ha='center', va='center', fontsize=7.6)

    def arrow(x1, y1, x2, y2):
        ax.annotate('', (x2, y2), (x1, y1), arrowprops={'arrowstyle': '->', 'lw': .8, 'color': '#444444'})

    box(.1, 2.55, 1.7, 'Câu hỏi\n(EN/VI)', '#F2F2F2')
    box(2.3, 4.4, 2.2, 'Embedding\nmultilingual-e5-base', '#DCE6F1')
    box(5.0, 4.4, 2.3, 'Cosine top-k=8\nchunk, ngưỡng 0,78', '#DCE6F1')
    box(2.3, .7, 2.2, 'Embedding → seed\nentity/fact (≥0,80)', '#FBE5D6')
    box(5.0, .7, 2.3, 'BFS ≤ 2 bước\n≤ 120 ứng viên', '#FBE5D6')
    box(7.8, .7, 2.2, 'Xác thực bằng chứng\nxếp hạng, 8 fact', '#FBE5D6')
    box(10.5, 2.55, 2.4, 'Context ≤ 16.000 ký tự\n(đoạn nguồn + citation)', '#E2EFDA')
    box(10.5, 4.4, 2.4, 'LLM sinh câu trả lời\n(chỉ bộ 24 câu)', '#F2F2F2')
    arrow(1.8, 3.2, 2.3, 4.7); arrow(1.8, 2.8, 2.3, 1.2)
    arrow(4.5, 4.85, 5.0, 4.85); arrow(7.3, 4.85, 10.5, 3.3)
    arrow(4.5, 1.15, 5.0, 1.15); arrow(7.3, 1.15, 7.8, 1.15); arrow(10.0, 1.4, 10.5, 2.7)
    arrow(11.7, 3.45, 11.7, 4.4)
    ax.text(3.4, 5.55, 'Nhánh RAG thuần (không dùng Neo4j)', fontsize=8, ha='left', style='italic')
    ax.text(2.3, .1, 'Nhánh GraphRAG (Neo4j); "Graph tắt BFS" bỏ khối BFS', fontsize=8, ha='left', style='italic')
    fig.tight_layout()
    fig.savefig(FIG / 'pipeline.png'); fig.savefig(FIG / 'pipeline.pdf')
    plt.close(fig)


if __name__ == '__main__':
    fig_recall()
    fig_pipeline()
    print(FIG)
