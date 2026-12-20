import json

from askgovuk import handler


def call(body, method="POST"):
    return handler.lambda_handler({"httpMethod": method, "body": json.dumps(body) if body is not None else None})


def test_rejects_empty_and_long_questions():
    assert call({"question": "  "})["statusCode"] == 400
    assert call({"question": "x" * 301})["statusCode"] == 400
    assert call({"nope": 1})["statusCode"] == 400


def test_preflight_returns_cors_headers():
    r = call(None, method="OPTIONS")
    assert r["statusCode"] == 204
    assert r["headers"]["Access-Control-Allow-Origin"] == "https://elcid.me"


def test_returns_answer_and_citations(monkeypatch):
    monkeypatch.setattr(
        handler,
        "answer",
        lambda q: {"answer": "Yes [1]", "abstained": False, "citations": ["https://www.gov.uk/x"], "sources": [{"n": 1, "url": "https://www.gov.uk/x", "title": "X", "section": "Y"}]},
    )
    r = call({"question": "hello?"})
    body = json.loads(r["body"])
    assert r["statusCode"] == 200 and body["sources"][0]["n"] == 1
