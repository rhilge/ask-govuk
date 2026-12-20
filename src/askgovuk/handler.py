"""AWS Lambda entry point behind API Gateway: POST /ask {"question": "..."}."""

import json
import os

from askgovuk.answer import answer

ALLOWED_ORIGIN = os.environ.get("ALLOWED_ORIGIN", "https://elcid.me")
MAX_QUESTION_CHARS = 300


def _response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": ALLOWED_ORIGIN,
            "Access-Control-Allow-Headers": "content-type,x-api-key",
            "Access-Control-Allow-Methods": "POST,OPTIONS",
        },
        "body": json.dumps(body),
    }


def lambda_handler(event: dict, context=None) -> dict:
    if event.get("httpMethod") == "OPTIONS":
        return _response(204, {})
    try:
        question = str(json.loads(event.get("body") or "{}").get("question", "")).strip()
    except (json.JSONDecodeError, AttributeError):
        return _response(400, {"error": "Send JSON like {\"question\": \"...\"}."})
    if not question:
        return _response(400, {"error": "Please include a question."})
    if len(question) > MAX_QUESTION_CHARS:
        return _response(400, {"error": f"Questions are limited to {MAX_QUESTION_CHARS} characters."})

    result = answer(question)
    return _response(
        200,
        {
            "answer": result["answer"],
            "abstained": result["abstained"],
            "citations": result["citations"],
            "sources": result["sources"],
            "disclaimer": "Not official HMRC advice. Answers come only from GOV.UK pages.",
        },
    )
