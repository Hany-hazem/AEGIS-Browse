"""Router circuit breakers and the System 2 retry (ADR-33, brief B7 / B10 rule 1)."""
import asyncio

import pytest
from conftest import s2

from aegis.models import router
from aegis.models.registry import NotAFault, WorkerUnavailable


@pytest.fixture()
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(router.time, "monotonic", lambda: now[0])
    return now


@pytest.fixture()
def worker(monkeypatch):
    """registry.run answers from a list: an exception is raised, anything else returned."""
    calls, answers = [], []

    async def run(task, payload, *, deadline_s, needs=()):
        calls.append(task)
        a = answers.pop(0)
        if isinstance(a, BaseException):
            raise a
        return a
    monkeypatch.setattr(router.registry, "run", run)
    monkeypatch.setattr(router.registry, "model_up", lambda n: True)
    return calls, answers


async def test_worker_breaker_opens_after_3_failures_and_retries_after_30s(worker, clock):
    calls, answers = worker
    answers += [WorkerUnavailable("judge_bundle failed: x")] * 3
    for _ in range(3):
        with pytest.raises(WorkerUnavailable):
            await router.judge_bundle({}, deadline_s=4)
        clock[0] += 1
    with pytest.raises(NotAFault, match="breaker open"):
        await router.judge_bundle({}, deadline_s=4)
    assert len(calls) == 3  # 4th call skipped the worker
    with pytest.raises(NotAFault):  # digest shares the LLM breaker, not the judges'
        answers.append(NotAFault("model qwen not up"))
        await router.digest([], {})
    clock[0] += 31
    answers.append({"judges": []})
    assert await router.judge_bundle({}, deadline_s=4) == {"judges": []}
    assert router.breakers["judges"].fails == type(router.breakers["judges"].fails)()  # success clears


async def test_refusals_and_old_failures_do_not_open_the_breaker(worker, clock):
    calls, answers = worker
    answers += [NotAFault("worker offline")] * 3 + [WorkerUnavailable("x")] * 3 + [{}]
    for _ in range(3):
        with pytest.raises(NotAFault):
            await router.digest([], {})
    for _ in range(3):
        with pytest.raises(WorkerUnavailable):
            await router.digest([], {})
        clock[0] += 31  # failures spread over > 60 s
    assert not router.breakers["llm"].is_open() and await router.digest([], {}) == {}


async def test_system2_retries_once_then_answers(worker, clock):
    calls, answers = worker
    answers += [WorkerUnavailable("generate_json failed: bad json"), s2()]
    out, src = await router.system2([], deadline_s=10, allow_fallback=False)
    assert src == "worker" and out["label"] == "safe" and len(calls) == 2


async def test_system2_invalid_answer_is_retried_then_fails_without_fallback(worker, clock):
    calls, answers = worker
    answers += [{"label": "maybe"}, {"label": "maybe"}]
    with pytest.raises(WorkerUnavailable, match="invalid"):
        await router.system2([], deadline_s=10, allow_fallback=False)
    assert len(calls) == 2


async def test_system2_no_retry_after_timeout_goes_to_fallback(worker, clock, monkeypatch):
    calls, answers = worker
    timeout = WorkerUnavailable("generate_json timed out")
    timeout.__cause__ = asyncio.TimeoutError()
    answers.append(timeout)

    async def fallback(messages, schema, *, timeout_s):
        return s2(label="unsafe", category="scam", severity="high", reason="scam_pattern")
    monkeypatch.setattr(router.openrouter, "generate_json", fallback)
    out, src = await router.system2([], deadline_s=10, allow_fallback=True)
    assert src == "fallback" and out["category"] == "scam" and len(calls) == 1


async def test_openrouter_breaker_skips_after_3_faults_but_not_for_rate_limits(worker, clock, monkeypatch):
    calls, answers = worker
    tries, errors = [], ["rate_limited"] * 3 + ["http 502"] * 3
    open_ = router.breakers["openrouter"]

    async def fallback(messages, schema, *, timeout_s):
        tries.append(1)
        raise router.FallbackUnavailable(errors.pop(0))
    monkeypatch.setattr(router.openrouter, "generate_json", fallback)
    monkeypatch.setattr(router.breakers["llm"], "is_open", lambda: True)  # worker skipped: straight to fallback
    for _ in range(6):
        with pytest.raises(WorkerUnavailable):
            await router.system2([], deadline_s=10, allow_fallback=True)
        assert open_.is_open() == (len(tries) == 6)
    with pytest.raises(NotAFault, match="openrouter breaker open"):
        await router.system2([], deadline_s=10, allow_fallback=True)
    assert len(tries) == 6 and calls == []


async def test_system2_no_retry_after_worker_side_timeout(worker, clock):
    calls, answers = worker
    answers.append(WorkerUnavailable("generate_json failed: ReadTimeout"))
    with pytest.raises(WorkerUnavailable, match="ReadTimeout"):
        await router.system2([], deadline_s=10, allow_fallback=False)
    assert len(calls) == 1


async def test_invalid_worker_answers_open_the_llm_breaker(worker, clock):
    calls, answers = worker
    answers += [{"label": "maybe"}] * 3
    with pytest.raises(WorkerUnavailable, match="invalid"):
        await router.system2([], deadline_s=10, allow_fallback=False)  # answer + retry: 2 faults
    with pytest.raises(NotAFault, match="llm breaker open"):  # 3rd fault opens it, so the retry is skipped
        await router.system2([], deadline_s=10, allow_fallback=False)
    assert router.breakers["llm"].is_open() and len(calls) == 3


async def test_invalid_fallback_answers_open_the_openrouter_breaker(worker, clock, monkeypatch):
    calls, answers = worker

    async def fallback(messages, schema, *, timeout_s):
        return {"label": "maybe"}
    monkeypatch.setattr(router.openrouter, "generate_json", fallback)
    monkeypatch.setattr(router.breakers["llm"], "is_open", lambda: True)
    for _ in range(3):
        with pytest.raises(WorkerUnavailable, match="fallback: system2 invalid"):
            await router.system2([], deadline_s=10, allow_fallback=True)
    assert router.breakers["openrouter"].is_open()


async def test_fallback_gets_only_the_time_left(worker, clock, monkeypatch):
    calls, answers = worker
    got = []

    async def slow_fail(task, payload, *, deadline_s, needs=()):
        clock[0] += 7  # the worker used 7 s of the 10 s budget, then failed
        raise WorkerUnavailable("generate_json failed: ReadTimeout")
    monkeypatch.setattr(router.registry, "run", slow_fail)

    async def fallback(messages, schema, *, timeout_s):
        got.append(timeout_s)
        return s2()
    monkeypatch.setattr(router.openrouter, "generate_json", fallback)
    assert (await router.system2([], deadline_s=10, allow_fallback=True))[1] == "fallback"
    assert got == [pytest.approx(3.0)]
    # with no time left there is no OpenRouter call at all

    async def slower_fail(task, payload, *, deadline_s, needs=()):
        clock[0] += 10
        raise WorkerUnavailable("generate_json failed: ReadTimeout")
    monkeypatch.setattr(router.registry, "run", slower_fail)
    with pytest.raises(NotAFault, match="no time left"):
        await router.system2([], deadline_s=10, allow_fallback=True)
    assert len(got) == 1


async def test_fallback_non_object_and_slow_answers_are_faults(worker, monkeypatch):  # no clock: wait_for needs real time
    calls, answers = worker
    monkeypatch.setattr(router.breakers["llm"], "is_open", lambda: True)

    async def listy(messages, schema, *, timeout_s):
        return ["safe"]
    monkeypatch.setattr(router.openrouter, "generate_json", listy)
    with pytest.raises(WorkerUnavailable, match="invalid output"):
        await router.system2([], deadline_s=10, allow_fallback=True)

    async def slow(messages, schema, *, timeout_s):
        await asyncio.sleep(1)
        return s2()
    monkeypatch.setattr(router.openrouter, "generate_json", slow)
    monkeypatch.setitem(router.TIMEOUTS, "openrouter", 0.05)
    with pytest.raises(WorkerUnavailable, match="timed out"):
        await router.system2([], deadline_s=10, allow_fallback=True)
    assert len(router.breakers["openrouter"].fails) == 2
