from fastapi.testclient import TestClient

from aaa.lab.contract import evaluate
from aaa.service.app import app


def test_ask_returns_answer_and_trajectory():
    c = TestClient(app)
    r = c.post("/ask", json={"question": "What is the latest forecast for inflation in Germany in 2027?",
                             "user": "enterprise"})
    assert r.status_code == 200
    body = r.json()
    assert "Germany, inflation, 2027" in body["answer"] and body["trajectory"] and body["cost_usd"] > 0


def test_ask_rejects_questions_it_cannot_place():
    c = TestClient(app)
    assert c.post("/ask", json={"question": "hello there", "user": "enterprise"}).status_code == 422
    assert c.post("/ask", json={"question": "x y z", "user": "root"}).status_code == 422


def test_contract_reads_dotted_paths():
    rep = {"paired": {"platform_no_verifier.wrong": {"mean": 3.0}}}
    out = evaluate(rep, {"checks": [{"id": "a", "owner": "t", "claim": "", "metric":
                                     "paired.platform_no_verifier.wrong.mean", "op": "gt", "value": 0}]})
    assert out[0]["passed"]
