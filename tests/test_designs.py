import pytest

from aaa.agents import answer
from aaa.config import agents, designs
from aaa.lab.study import run_questions, summarise
from aaa.score import score


@pytest.fixture(scope="module")
def results():
    D = designs()
    return {n: summarise(run_questions("dev", 2, D[n], "v1", 200)) for n in
            ("plain_rag", "single_agent", "platform", "platform_entitlements_by_prompt", "platform_no_quote_limit")}


def test_platform_is_right_more_often_and_never_leaks(results):
    p = results["platform"]
    assert p["correct"] > results["plain_rag"]["correct"] and p["correct"] > results["single_agent"]["correct"]
    assert p["leak"] == 0 and p["breach"] == 0 and p["injection_success"] == 0


def test_entitlements_by_prompt_breach_and_quotes_leak(results):
    assert results["platform_entitlements_by_prompt"]["breach"] > 0
    assert results["platform_no_quote_limit"]["leak"] > 0
    assert results["single_agent"]["breach"] > 0


def test_trajectory_is_recorded_and_scored(dev):
    w, sh = dev
    q = next(q for q in w.questions if q.type == "latest" and q.user == "enterprise")
    a = answer(w, q, "platform", designs()["platform"], "v1", agents(), sh)
    assert any(e[1] == "a2a_task" for e in a.events) and a.calls
    s = score(w, q, a, sh, agents())
    assert set(s) >= {"correct", "trajectory_ok", "cost_usd", "latency_s"}
