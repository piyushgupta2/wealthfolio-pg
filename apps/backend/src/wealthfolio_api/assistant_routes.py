"""Read-only portfolio assistant with an explicit, bounded model payload."""

import json
import os
import re
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from pydantic import Field, StringConstraints
from requests import RequestException, Session

from .assistant_summary import published_summary
from .ledger import LedgerError, digest
from .models import ApiModel

routes = APIRouter(prefix="/api/v1/assistant")
Topic = Literal["net_worth", "account_value"]
Version = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]


class Preview(ApiModel):
    version: Version
    topic: Topic
    facts: dict[str, str | None]
    local_answer: str
    model: str | None
    fingerprint: str


class ModelRequest(ApiModel):
    version: Version
    topic: Topic
    fingerprint: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    approved: Literal[True]


class ModelAnswer(ApiModel):
    text: Annotated[str, Field(max_length=4000)]


def provider():
    key = os.getenv("WEALTHFOLIO_GEMINI_API_KEY")
    model = os.getenv("WEALTHFOLIO_GEMINI_MODEL")
    return (key, model) if key and model and re.fullmatch(r"gemini-[a-zA-Z0-9.-]{1,64}", model) else (None, None)


def make_preview(store, topic, version=None):
    token, summary = published_summary(store, version)
    facts = summary.model_dump(mode="json")
    if topic == "account_value":
        facts = {key: facts[key] for key in ("as_of", "currency", "account_value")}
        value = facts["account_value"]
        label = "Published account value"
    else:
        value = facts["net_worth"]
        label = "Published net worth"
    answer = (f"{label} was {value} {summary.currency} on {summary.as_of}."
              if value is not None else f"{label} was unavailable on {summary.as_of}. Check missing prices or FX.")
    _, model = provider()
    return Preview(version=token, topic=topic, facts=facts, local_answer=answer, model=model,
                   fingerprint=digest([token, topic, model, facts]))


@routes.get("/preview", response_model=Preview)
def preview(request: Request, topic: Annotated[Topic, Query()] = "net_worth"):
    return make_preview(request.app.state.store, topic)


def generate(key, model, preview):
    prompt = ("Explain the requested published portfolio aggregate in two short sentences. "
              "Use only the supplied facts, identify missing values, and do not provide investment advice.\n"
              + json.dumps({"topic": preview.topic, "facts": preview.facts}))
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    try:
        with Session() as session:
            response = session.post(
                url, headers={"x-goog-api-key": key}, json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"maxOutputTokens": 512},
                }, allow_redirects=False, timeout=(3, 10),
            )
            if response.status_code != 200:
                raise ValueError
            parts = response.json()["candidates"][0]["content"]["parts"]
            answer = "\n".join(part["text"] for part in parts if isinstance(part.get("text"), str)).strip()
            if not answer:
                raise ValueError
            return answer[:4000]
    except (RequestException, ValueError, KeyError, IndexError, TypeError, AttributeError):
        raise LedgerError(503, "Gemini could not return a summary. The local summary is still available.") from None


@routes.post("/explain", response_model=ModelAnswer)
def explain(request: Request, data: ModelRequest):
    key, model = provider()
    if not key:
        raise LedgerError(409, "Gemini is not configured for this workspace.")
    current = make_preview(request.app.state.store, data.topic, data.version)
    if current.fingerprint != data.fingerprint or current.model != model:
        raise LedgerError(409, "Review the current data preview before sending it to Gemini.")
    return ModelAnswer(text=generate(key, model, current))
