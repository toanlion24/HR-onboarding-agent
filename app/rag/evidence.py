"""Locate a quotation in Markdown while retaining its exact source offsets."""
import re
import unicodedata


def _mapped_text(text):
    hidden = set()
    # Rendered Markdown links omit destination URLs and label delimiters.
    for match in re.finditer(r"\[([^\]\n]+)\]\([^\n]*?\)", text):
        hidden.add(match.start())
        hidden.update(range(match.end(1), match.end()))
    chars, offsets = [], []
    for index, char in enumerate(text):
        if index in hidden or char in "*_`[]":
            continue
        value = unicodedata.normalize("NFKC", char).replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
        for c in value:
            if c.isspace():
                if chars and chars[-1] != " ":
                    chars.append(" ")
                    offsets.append(index)
            else:
                chars.append(c)
                offsets.append(index)
    return "".join(chars).rstrip(), offsets


def source_span(source: str, quotation: str) -> str:
    """Accept only a continuous source passage, never a paraphrase or a summary.

    Matching ignores Markdown emphasis/link markup and quote typography. Returned
    evidence is always the original source substring including its markup.
    """
    # Evidence stored from a previous match may start inside a Markdown link.
    # An exact contiguous raw span is already sufficient and must round-trip.
    if quotation and quotation in source:
        return quotation
    text, offsets = _mapped_text(source)
    quote, _ = _mapped_text(quotation)
    quote = quote.strip()
    position = text.find(quote) if quote else -1
    if position < 0:
        raise ValueError(f"Evidence is not a verbatim span of its source chunk: {quotation!r}")
    return source[offsets[position]:offsets[position + len(quote) - 1] + 1]
