"""Compatibility entry point for mechanical precheck and pinned direct review."""
from scripts.review_protocol import precheck,cli


def score_case(case,gold):
    return precheck(case,gold)


if __name__=='__main__':cli()
