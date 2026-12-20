"""Local, Ragas-style evaluation — no LLM judge, no API key.

Ragas (the real library) uses an LLM to judge faithfulness etc. Here
the same three ideas are approximated with transparent token maths so
they run anywhere and every number can be explained:

- faithfulness: fraction of the answer's content tokens that appear in
  the retrieved context. Extractive answers should score ~1.0; a
  hallucinated answer would score low.
- context_precision: fraction of retrieved chunks that come from the
  expected source document for that question.
- answer_relevance: fraction of the question's content tokens covered
  by the answer, blended with expected-keyword recall when keywords
  are provided.

These are approximations for a learning project, labelled as such —
not a substitute for human/LLM-judged evaluation in production.
"""
from __future__ import annotations

import re

from .text import content_tokens

_CITATION_RE = re.compile(r"\[[^\]]+#\d+\]")


def faithfulness(answer: str, context_texts: list[str]) -> float:
    answer_terms = content_tokens(_CITATION_RE.sub("", answer))
    if not answer_terms:
        return 0.0
    context_terms: set[str] = set()
    for text in context_texts:
        context_terms |= content_tokens(text)
    supported = answer_terms & context_terms
    return len(supported) / len(answer_terms)


def context_precision(retrieved_sources: list[str], expected_source: str) -> float:
    if not retrieved_sources:
        return 0.0
    hits = sum(1 for s in retrieved_sources if s == expected_source)
    return hits / len(retrieved_sources)


def answer_relevance(question: str, answer: str,
                     expected_keywords: list[str] | None = None) -> float:
    question_terms = content_tokens(question)
    answer_terms = content_tokens(_CITATION_RE.sub("", answer))
    coverage = (
        len(question_terms & answer_terms) / len(question_terms)
        if question_terms else 0.0
    )
    if not expected_keywords:
        return coverage
    keyword_hits = sum(
        1 for kw in expected_keywords if kw.lower() in answer.lower()
    )
    keyword_recall = keyword_hits / len(expected_keywords)
    return 0.5 * coverage + 0.5 * keyword_recall


# Sample Q&A set over the bundled sample company docs. expected_source
# is the document that should be retrieved; keywords should appear in
# a correct answer.
SAMPLE_QA: list[dict] = [
    {
        "question": "How many days of paid annual leave do employees get?",
        "expected_source": "leave-policy.md",
        "expected_keywords": ["24", "annual leave"],
    },
    {
        "question": "What is the sick leave policy and when is a medical certificate needed?",
        "expected_source": "leave-policy.md",
        "expected_keywords": ["sick leave", "medical certificate"],
    },
    {
        "question": "How many days per week can employees work from home?",
        "expected_source": "remote-work-policy.md",
        "expected_keywords": ["work from home", "days"],
    },
    {
        "question": "What is the expense limit for meals during business travel?",
        "expected_source": "expense-policy.md",
        "expected_keywords": ["meals", "per day"],
    },
    {
        "question": "What is the API rate limit for the Acme Cloud API?",
        "expected_source": "product-api-docs.md",
        "expected_keywords": ["rate limit", "requests per minute"],
    },
    {
        "question": "How do I rotate an API key?",
        "expected_source": "product-api-docs.md",
        "expected_keywords": ["api key", "rotate"],
    },
    {
        "question": "What should the on-call engineer do first during a SEV-1 incident?",
        "expected_source": "incident-runbook.md",
        "expected_keywords": ["sev-1", "incident commander"],
    },
    {
        "question": "What is the response time SLA for priority 1 support tickets?",
        "expected_source": "support-sla.md",
        "expected_keywords": ["priority 1", "hour"],
    },
    {
        "question": "What happens during the first week of onboarding for a new engineer?",
        "expected_source": "onboarding-guide.md",
        "expected_keywords": ["onboarding", "buddy"],
    },
    {
        "question": "How often must employees change their passwords and use MFA?",
        "expected_source": "security-policy.md",
        "expected_keywords": ["password", "mfa"],
    },
]
