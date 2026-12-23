"""Provider-specific generation options kept out of retrieval logic."""
from urllib.parse import urlsplit


def generation_options(base_url, model, temperature, reasoning_effort="low"):
    if (urlsplit(base_url).hostname == "api.groq.com"
            and model in {"openai/gpt-oss-120b", "openai/gpt-oss-20b"}):
        return {"temperature": temperature, "reasoning_effort": reasoning_effort,
                "extra_body": {"include_reasoning": False}}
    if (urlsplit(base_url).hostname == "generativelanguage.googleapis.com"
            and model.startswith(("gemini-3.", "gemini-3-"))):
        # Gemini 3.6+ ignores custom temperature; low thinking supports factual QA.
        return {"reasoning_effort": reasoning_effort}
    return {"temperature": temperature}
