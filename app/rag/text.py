"""Text normalization utilities; no policy vocabulary or retrieval decisions."""
import re
import unicodedata
from functools import lru_cache

from .graph_schema import normalized

WORDS = re.compile(r"\w+", re.UNICODE)
STOP = set("the a an is are be to of for and or in on at as by with from what which who how much many does do can may should i my we our you your it this that if then have has get give me please about under through when where will would must any all per than vào của các cho những nào gì ai tôi bạn có được thì là với và hay để một cần phải bao nhiêu không khi ở theo qua trong trên đến việc ngày tháng năm".split())


@lru_cache(maxsize=32768)
def phrase(text):
    text = unicodedata.normalize('NFD', normalized(text)).replace('đ', 'd')
    return ' '.join(WORDS.findall(''.join(c for c in text if not unicodedata.combining(c))))


def contains(text, fragment):
    return bool(fragment) and f' {fragment} ' in f' {text} '


FOLDED_STOP = frozenset(phrase(t) for t in STOP)


def terms(text):
    """Literal tokens for diagnostics only; never inject synthetic concepts."""
    return frozenset(t for t in phrase(text).split() if t not in FOLDED_STOP)


def passage_terms(text):
    text = re.sub(r'^> Phạm vi:.*$', '', text, flags=re.M)
    return terms(re.sub(r'<a\s+id="[^"]+"></a>', '', text))
