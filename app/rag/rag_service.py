"""Plain RAG answer service and shared experimental answer generator."""
import re
from time import perf_counter
from urllib.parse import urlsplit

from openai import OpenAI

from ..config import settings
from .conversation import bounded_history, contextual_query
from .llm_gateway import complete
from .llm_options import generation_options
from .prompts import SYSTEM_PROMPT
from .vector_retrieval import VectorRetriever

NO_INFORMATION = 'Mình chưa thấy thông tin này trong tài liệu HR hiện có. Bạn có thể liên hệ HR để xác nhận.'


class RAGService:
    def __init__(self):
        self.client = OpenAI(base_url=settings.llm_base_url, api_key=settings.api_key,
                             timeout=settings.llm_request_timeout, max_retries=0)
        self.fallback_client = (OpenAI(base_url=settings.llm_fallback_base_url,
            api_key=settings.llm_fallback_api_key, timeout=settings.llm_request_timeout, max_retries=0)
            if settings.llm_fallback_base_url else None)

    def close(self):
        self.client.close()
        if self.fallback_client:
            self.fallback_client.close()

    def generate(self, question, context, sources, history=None, *, allow_fallback=True, max_tokens=1024):
        if not context or not sources:
            return dict(answer=NO_INFORMATION, answer_mode='abstained', model_called=False, context=context)
        response, metrics = complete(self.client,
            fallback_client=self.fallback_client if allow_fallback else None,
            fallback_model=settings.llm_fallback_model, model=settings.llm_model,
            messages=[{'role': 'system', 'content': SYSTEM_PROMPT}, *bounded_history(history or []),
                {'role': 'user', 'content': f'Câu hỏi của nhân viên:\n{question}\n\n'
                    f'Tài liệu nội bộ liên quan:\n{context}\n\n'
                    'Trả lời bằng tiếng Việt, chỉ dùng tài liệu được cung cấp và trích dẫn [1], [2]. '
                    'Nếu thiếu thông tin, nêu rõ chưa thấy thông tin thay vì phỏng đoán.'}],
            max_tokens=max_tokens,
            **generation_options(settings.llm_base_url, settings.llm_model, .2, settings.llm_reasoning_effort))
        raw = response.choices[0].message.content or ''
        ids = [int(n) for group in re.findall(r'\[(\d+(?:\s*,\s*\d+)*)\]', raw) for n in group.split(',')]
        invalid = [n for n in ids if not 1 <= n <= len(sources)]
        issues = ['invalid_citation'] if invalid else []
        if not ids:
            issues.append('missing_citation')
        usage = getattr(response, 'usage', None)
        return dict(answer=NO_INFORMATION if issues else raw,
            answer_mode='abstained' if issues else 'generated', model_called=True,
            context=context, model_answer_before_checks=raw, citation_checks=issues,
            usage=usage.model_dump() if usage is not None else None,
            **{'provider': urlsplit(str(self.client.base_url)).hostname, 'model': settings.llm_model,
               'fallback_used': False, **metrics})

    def answer(self, question, history=None):
        started = perf_counter()
        history = bounded_history(history or [])
        query = contextual_query(question, history)
        result = VectorRetriever().retrieve(query)
        generated = self.generate(question, result['context'], result['sources'], history)
        return dict(answer=generated.pop('answer'), sources=result['sources'], retrieval=dict(
            strategy='rag', retrieval_strategy='dense_chunk', used_context=bool(result['sources']),
            best_score=max((h['score'] for h in result['hits']), default=0),
            execution_ms=round((perf_counter()-started)*1000, 2),
            retrieval_ms=result['trace']['elapsed_ms'], contextualized_query=query,
            retrieval_trace=result['trace'], **generated))
