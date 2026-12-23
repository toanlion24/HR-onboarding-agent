"""Compatibility entry point: no automatic semantic grades or fallback passes."""
from scripts.review_protocol import precheck,cli


def judge_single(case,gold):
    return precheck(case,gold)


if __name__=='__main__':cli()
