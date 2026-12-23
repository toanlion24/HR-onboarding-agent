"""Conservative check for unsupported addition of separately quoted policy amounts."""
import re
from .graph_search import phrase

ADDITION=re.compile(r'\b(?:cong voi|cong them|tong cong la)\b')


def unsupported_addition(answer,evidence):
    for paragraph in re.split(r'\n\s*\n',answer):
        text=phrase(re.sub(r'\[\d+\]','',paragraph))
        match=ADDITION.search(text)
        if not match:continue
        if re.search(r'(?:khong|chua)(?:\s+(?:duoc|the|tu|nen|phep)){0,3}\s*$',text[:match.start()]):continue
        amounts=set(re.findall(r'\b\d+\b',text))
        if len(amounts)<2:continue
        if not any(ADDITION.search(phrase(span)) and amounts<=set(re.findall(r'\b\d+\b',phrase(span))) for span in evidence):
            return True
    return False


def quoted_evidence_answer(facts,question='', *, return_trace=False):
    from .evidence_selection import excerpt
    result = excerpt(facts, question, 'Chưa có căn cứ để tự cộng các mức quyền lợi. Tài liệu ghi:')
    return result if return_trace else result[0]


def _numeric_text(text):
    names='zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split()
    numbers={word:str(i) for i,word in enumerate(names)}
    return re.sub(r'\b('+'|'.join(numbers)+r')\b',lambda m:numbers[m.group().casefold()],text,flags=re.I)


MONTH_NAMES = {
    'january': '1', 'february': '2', 'march': '3', 'april': '4',
    'may': '5', 'june': '6', 'july': '7', 'august': '8',
    'september': '9', 'october': '10', 'november': '11', 'december': '12',
}


def _numbers(text):
    text=_numeric_text(text)
    def normalize(value):
        value=re.sub(r'(?<=\d)[ ,](?=\d{3}(?:\D|$))','',value)
        if re.fullmatch(r'\d{1,3}(?:[,.]\d{3})+',value):return re.sub(r'[,.]','',value)
        return value.replace(',','.')
    nums = {normalize(m.group()) for m in re.finditer(r'\d+(?:[,.]\d+)*',text)}
    month_pattern = r'\b(january|february|march|april|june|july|august|september|october|november|december)\b'
    for m in re.finditer(month_pattern, text, re.I):
        nums.add(MONTH_NAMES[m.group().casefold()])
    if re.search(r'\bMay\b|(?:\d{1,2}|from|between|to|in|of|and)\s+may\b|\bmay\s+(?:\d{1,2}|and|to)\b', text, re.I):
        nums.add('5')
    return nums


UNIT=r'(?:working\s+days?|days?|ngày(?:\s+làm\s+việc)?|weeks?|tuần|months?|tháng|years?|năm|hours?|giờ|minutes?|mins?|phút|seconds?|secs?|giây|percent|%)'


def _quantity_tokens(text):
    text=_numeric_text(text)
    units={'day':'day','days':'day','working days':'working_day','working day':'working_day','ngày':'day','ngày làm việc':'working_day',
           'week':'week','weeks':'week','tuần':'week','month':'month','months':'month','tháng':'month',
           'year':'year','years':'year','năm':'year','hour':'hour','hours':'hour','giờ':'hour',
           'minute':'minute','minutes':'minute','min':'minute','mins':'minute','phút':'minute',
           'second':'second','seconds':'second','sec':'second','secs':'second','giây':'second',
           'percent':'%','%':'%'}
    return {(next(iter(_numbers(n))),units[' '.join(u.casefold().split())]) for n,u in re.findall(r'(?<!tháng\s)(?<!thang\s)(?<!ngày\s)(?<!ngay\s)(\d+(?:[,.]\d+)*)\s*('+UNIT+r')(?!\w)',text,re.I)}


def _canonical_quantity(number,unit):
    from decimal import Decimal,InvalidOperation
    try:value=Decimal(number)
    except InvalidOperation:return (number,'invalid_quantity')
    if unit in {'hour','minute','second'}:
        return (value*{'hour':3600,'minute':60,'second':1}[unit],'elapsed_second')
    return (value,unit)


def _quantities(text):
    return {_canonical_quantity(n,u) for n,u in _quantity_tokens(text)}


def _currencies(text):
    mapping={'£':'GBP','€':'EUR','$':'USD','₫':'VND','đ':'VND'}
    values=set()
    for unit,number in re.findall(r'(£|€|\$|₫)\s*(\d+(?:[,.]\d+)*)',text):
        values.add((next(iter(_numbers(number))),mapping[unit]))
    for number,unit in re.findall(r'(\d+(?:[,.]\d+)*)\s*(GBP|EUR|USD|VND|₫)\b',text,re.I):
        values.add((next(iter(_numbers(number))),mapping.get(unit,unit.upper())))
    return values


def is_plain_abstention(answer):
    """An uncertainty-only response need not cite a non-existent policy claim.

    Mixed factual answers retain citation/quantity checks. This is deliberately
    narrower than finding a 'not found' phrase anywhere in arbitrary prose.
    """
    text = phrase(answer)
    missing = re.search(r'\b(?:chua tim thay|chua thay|khong tim thay|chua co thong tin|khong co thong tin|chua du thong tin|chua du can cu|chua co can cu)\b', text)
    if not missing or _numbers(answer) or _currencies(answer):
        return False
    if re.search(r'\b(?:duoc phep|khong duoc|bat buoc|ban duoc|nhan vien duoc|cong ty cho|cong ty tra|cong ty ho tro|phai nop|phai hoan thanh)\b', text):
        return False
    # Only an uncertainty statement and optional request to clarify/contact HR.
    sentences = re.split(r'(?<=[.!?])\s+|\n+', answer.strip())
    for sentence in sentences:
        folded = phrase(sentence)
        if not folded:
            continue
        if re.search(r'\b(?:chua|khong).*(?:thong tin|tim thay|thay|can cu)\b', folded):
            continue
        if re.search(r'\b(?:lien he|hoi lai|xac nhan|cho biet|lam ro|mo ta|cung cap them)\b', folded):
            continue
        return False
    return True


def answer_issues(answer, facts, *, valid_citation_ids=None):
    """Deterministic citation/quantity checks; not a general entailment judge."""
    matches=list(re.finditer(r'\[(\d+(?:\s*,\s*\d+)*)\]|【(\d+(?:\s*,\s*\d+)*)】',answer))
    ids=[int(i) for m in matches for i in (m.group(1) or m.group(2)).split(',')]
    issues=[]
    if not ids and not is_plain_abstention(answer):issues.append('missing_citation')
    valid_ids = valid_citation_ids if valid_citation_ids is not None else set(range(1, len(facts) + 1))
    if any(i not in valid_ids for i in ids):return ['invalid_citation']
    # Numeric claims must cite their own supporting sentence/paragraph. Do not
    # let a citation elsewhere in the answer validate a fabricated amount.
    for block in re.split(r'\n+|(?<=[.!?])\s+(?=[A-ZÀ-ỸĐ])',answer):
        refs=[int(i) for m in re.finditer(r'\[(\d+(?:\s*,\s*\d+)*)\]|【(\d+(?:\s*,\s*\d+)*)】',block)
              for i in (m.group(1) or m.group(2)).split(',')]
        claim=re.sub(r'\[[\d,\s]+\]|【[\d,\s]+】','',block)
        claim=re.sub(r'^\s*\d+[.)]\s*','',claim)
        if not _numbers(claim):continue
        if not refs:issues.append('uncited_numeric_claim');continue

        # A negation elsewhere in the block must not exempt numeric claims.
        evidence='\n'.join(facts[i-1].evidence+'\n'+facts[i-1].chunk_context for i in refs)
        # Exact clock-unit conversions are allowed; work days/months/years are
        # deliberately not converted to hours or days without a policy basis.
        converted={n for n,u in _quantity_tokens(claim) if u in {'hour','minute','second'}
                   and _canonical_quantity(n,u) in _quantities(evidence)}
        if not _numbers(claim)<=(_numbers(evidence)|converted):issues.append('unsupported_number')
        if not _quantities(claim)<=_quantities(evidence):issues.append('unsupported_unit')
        if not _currencies(claim)<=_currencies(evidence):issues.append('unsupported_currency')
    return sorted(set(issues))


def _excerpt(facts,question,prefix):
    from .evidence_selection import excerpt
    return excerpt(facts, question, prefix)[0]


def grounded_excerpt(facts,question='', *, return_trace=False):
    from .evidence_selection import excerpt
    result = excerpt(facts, question, 'Chưa xác minh được đầy đủ câu trả lời do AI tạo. Nguồn liên quan ghi:')
    return result if return_trace else result[0]
