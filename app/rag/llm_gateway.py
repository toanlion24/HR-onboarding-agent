"""Bounded concurrency and explicit retries for interactive LLM requests."""
import json
import logging
import math
import random
import time
import hashlib
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from functools import lru_cache
from threading import BoundedSemaphore, Lock
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from openai import APIConnectionError, APIStatusError, APITimeoutError

from ..config import settings
from .llm_options import generation_options

logger = logging.getLogger(__name__)
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
logger.setLevel(logging.INFO)
logger.propagate = False


class LLMUnavailable(Exception):
    def __init__(self, code, status, message, request_id, attempts=0, provider_status=None, retry_after=5):
        super().__init__(message)
        self.code, self.status = code, status
        self.request_id, self.attempts = request_id, attempts
        self.provider_status = provider_status
        self.retry_after = retry_after
        self.provider_errors = []


@lru_cache(maxsize=8)
def _gate(capacity):
    # Shared across requests within this server process.
    return BoundedSemaphore(capacity)


def _retry_after(response):
    value = response.headers.get("retry-after") if response is not None else None
    if not value:
        return 0
    try:
        seconds = float(value)
        return max(0, seconds) if math.isfinite(seconds) else 0
    except ValueError:
        try:
            return max(0, (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds())
        except (ValueError, TypeError, OverflowError):
            return 0


def _run(client, kwargs, request_id, started, deadline, retries, offset=0):
    for local_attempt in range(1, retries + 2):
        attempt = offset + local_attempt
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise LLMUnavailable("llm_timeout", 504, "Dịch vụ AI phản hồi quá lâu. Vui lòng thử lại.", request_id, attempt - 1)
        timeout = min(settings.llm_request_timeout, remaining)
        try:
            # Disable SDK retries: only this layer owns the retry policy.
            response = client.with_options(max_retries=0, timeout=httpx.Timeout(
                timeout, connect=min(5, timeout), pool=min(2, timeout))).chat.completions.create(**kwargs)
            if (not response.choices or not response.choices[0].message.content
                    or not response.choices[0].message.content.strip()):
                raise LLMUnavailable("llm_empty_response", 502, "Dịch vụ AI chưa trả về nội dung. Vui lòng thử lại.", request_id, attempt)
            metrics = {"request_id": request_id, "attempts": attempt,
                       "llm_ms": round((time.monotonic() - started) * 1000, 2)}
            logger.info("llm_success %s", json.dumps(metrics))
            return response, metrics
        except (APITimeoutError, APIConnectionError, APIStatusError) as exc:
            status = getattr(exc, "status_code", None)
            timed_out = isinstance(exc, APITimeoutError)
            retryable = isinstance(exc, APIConnectionError) or status in {408, 429, 500, 502, 503, 504}
            if timed_out or status in {408, 504}:
                code, http_status, message = "llm_timeout", 504, "Dịch vụ AI phản hồi quá lâu. Vui lòng thử lại."
            elif status == 429:
                code, http_status, message = "llm_rate_limited", 503, "Dịch vụ AI đang giới hạn lượt gọi. Vui lòng thử lại sau."
            elif status in {400, 401, 403, 404, 422}:
                code, http_status, message = "llm_configuration", 502, "Cấu hình dịch vụ AI chưa hợp lệ. Vui lòng liên hệ quản trị viên."
            else:
                code, http_status, message = "llm_unavailable", 503, "Tạm thời không kết nối được dịch vụ AI. Vui lòng thử lại sau."
            # Never log raw exception text, provider response bodies, prompts or keys.
            logger.warning("llm_attempt_failed %s", json.dumps({
                "request_id": request_id, "attempt": attempt, "error_type": type(exc).__name__,
                "provider_status": status, "elapsed_ms": round((time.monotonic() - started) * 1000, 2)}))
            provider_delay = _retry_after(getattr(exc, "response", None))
            failure = LLMUnavailable(code, http_status, message, request_id, attempt, status,
                                     max(5, math.ceil(provider_delay)))
            if not retryable or local_attempt > retries:
                raise failure from None
            delay = max(provider_delay,
                        min(4, 0.5 * 2 ** (local_attempt - 1)) + random.uniform(0, 0.25))
            if delay + 1 >= deadline - time.monotonic():
                raise failure from None
            time.sleep(delay)

_cooldowns = {}
_cooldown_lock = Lock()


def _identity(client, model):
    # Different keys/models have independent quota; credentials never enter logs.
    return (str(client.base_url), model,
            hashlib.sha256(str(client.api_key).encode()).hexdigest())


def _provider(base_url):
    host = urlsplit(str(base_url)).hostname
    return {"generativelanguage.googleapis.com": "gemini", "api.groq.com": "groq"}.get(host, "custom")


def complete(client, *, fallback_client=None, fallback_model="", total_timeout=None, **kwargs):
    """One concurrency slot and deadline for the entire provider chain.

    With a fallback, try each provider once: retrying an exhausted primary first
    wastes the interactive time budget. Later requests prefer the primary again
    when its process-local cooldown expires. Single-provider retries are unchanged.
    """
    request_id = uuid4().hex
    started = time.monotonic()
    budget = settings.llm_total_timeout if total_timeout is None else min(total_timeout, settings.llm_total_timeout)
    if budget <= 0:
        raise LLMUnavailable("llm_timeout", 504, "Dịch vụ AI phản hồi quá lâu. Vui lòng thử lại.", request_id)
    deadline = started + budget
    gate = _gate(settings.llm_max_concurrency)
    if not gate.acquire(timeout=min(settings.llm_queue_timeout, budget)):
        raise LLMUnavailable("llm_busy", 503, "Dịch vụ trả lời đang bận. Vui lòng thử lại sau.", request_id)
    try:
        if fallback_client is None:
            return _run(client, kwargs, request_id, started, deadline, settings.llm_max_retries)
        if not fallback_model:
            raise ValueError("Fallback model is required")
        fallback_kwargs = {k: v for k, v in kwargs.items()
                           if k not in {"model", "temperature", "reasoning_effort", "extra_body"}}
        fallback_kwargs.update(model=fallback_model, **generation_options(
            str(fallback_client.base_url), fallback_model, kwargs.get("temperature", .2),
            settings.llm_reasoning_effort))
        attempts = 0
        failures, waiting = [], []
        last_failure = None
        for index, (provider_client, options) in enumerate(((client, kwargs), (fallback_client, fallback_kwargs))):
            key = _identity(provider_client, options["model"])
            now = time.monotonic()
            with _cooldown_lock:
                until, prior_code, prior_status = _cooldowns.get(key, (0, None, None))
                wait = until - now
                if wait <= 0:
                    _cooldowns.pop(key, None)
            if wait > 0:
                waiting.append(wait)
                failures.append({"provider": _provider(provider_client.base_url), "code": prior_code,
                                 "provider_status": prior_status, "skipped_cooldown": True})
                continue
            try:
                response, metrics = _run(provider_client, options, request_id, started, deadline, 0, attempts)
                metrics.update(provider=_provider(provider_client.base_url), model=options["model"],
                               fallback_used=bool(index), provider_errors=failures)
                logger.info("llm_provider_selected %s", json.dumps(metrics))
                return response, metrics
            except LLMUnavailable as exc:
                # Configuration/authentication errors require a fix, not silent masking.
                if exc.code == "llm_configuration":
                    exc.provider_errors = failures + [{"provider": _provider(provider_client.base_url),
                        "code": exc.code, "provider_status": exc.provider_status}]
                    raise
                if exc.attempts == attempts:
                    # Deadline expired before this provider was called.
                    exc.provider_errors = failures
                    raise
                attempts = exc.attempts
                failures.append({"provider": _provider(provider_client.base_url), "code": exc.code,
                                 "provider_status": exc.provider_status})
                cooldown = max(60, exc.retry_after) if exc.code == "llm_rate_limited" else max(5, exc.retry_after)
                with _cooldown_lock:
                    _cooldowns[key] = (time.monotonic() + cooldown, exc.code, exc.provider_status)
                waiting.append(cooldown)
                last_failure = exc
        if last_failure is None:
            prior = failures[0]
            last_failure = LLMUnavailable(prior['code'], 503,
                "Các dịch vụ AI đang tạm giới hạn hoặc không khả dụng. Vui lòng thử lại sau.",
                request_id, attempts, prior['provider_status'])
        last_failure.retry_after = max(1, math.ceil(min(waiting)))
        last_failure.provider_errors = failures
        raise last_failure
    finally:
        gate.release()
