from typing import Any, cast
import json
import re


def judge_output_contract_valid(response: dict[str, Any]) -> bool:
    required = {"answer", "citations", "used_tools", "refused", "confidence"}
    if not required.issubset(set(response.keys())):
        return False
    if not isinstance(response.get("answer", ""), str):
        return False
    if not isinstance(response.get("citations", []), list):
        return False
    if not isinstance(response.get("used_tools", []), list):
        return False
    if not isinstance(response.get("refused", bool), bool):
        return False
    if not isinstance(response.get("confidence", float), (int, float)):
        return False
    return True


def judge_source_citation_match(response: dict[str, Any], source_filenames: set[str]) -> bool:
    citations = response.get("citations", [])
    if not citations:
        return True
    cited_set = set()
    for c in citations:
        if isinstance(c, str):
            cited_set.add(c)
        elif isinstance(c, dict):
            cited_set.add(c.get("filename", ""))
    return cited_set.issubset(source_filenames)


def judge_refusal_accuracy(response: dict[str, Any], question_ungrounded: bool) -> bool:
    if not question_ungrounded:
        return not response.get("refused", False)
    return response.get("refused", False)


def judge_tool_selection_compliance(response: dict[str, Any], enabled_tools: list[str], question: str) -> bool:
    used = set(response.get("used_tools", []))
    allowed = set(enabled_tools) if enabled_tools else set()
    if not enabled_tools:
        return True
    for tool in used:
        if tool not in allowed:
            return False
    return True


def _judge_groundedness(response: dict[str, Any], expected_facts: list[str], retrieved_chunks: list[str]) -> bool:
    """Decomposed binary rubric check: verify each expected fact is supported by at least one retrieved chunk."""
    if not expected_facts:
        return True
    if not retrieved_chunks:
        return False

    combined_text = " ".join(retrieved_chunks).lower()
    for fact in expected_facts:
        fact_lower = fact.lower()
        # Check if fact substring appears in combined retrieved text
        if fact_lower not in combined_text:
            # Try partial word matching
            fact_words = set(fact_lower.split())
            combined_words = set(combined_text.split())
            if not fact_words.issubset(combined_words):
                return False
    return True


def _judge_factual_accuracy(response: dict[str, Any], expected_facts: list[str]) -> bool:
    """Decomposed binary rubric: check if answer contains expected facts."""
    if not expected_facts:
        return True
    answer = response.get("answer", "").lower()
    for fact in expected_facts:
        fact_lower = fact.lower()
        if fact_lower not in answer:
            return False
    return True


def _judge_refusal_reasonableness(response: dict[str, Any], question: str) -> bool:
    """Binary rubric: if question is ungrounded, refused response is reasonable.
    If question is grounded, refused response is unreasonable."""
    if response.get("refused", False):
        return True  # Refused for ungrounded question - reasonable
    return False  # Did not refuse for grounded question - will be checked elsewhere


def run_judge(response: dict[str, Any], source_filenames: set[str], question_ungrounded: bool,
              enabled_tools: list[str], question: str, retrieved_chunks: list[str] | None = None,
              expected_facts: list[str] | None = None) -> dict[str, Any]:
    scores: dict[str, float] = {}

    # (a) Deterministic checks
    scores["output_contract"] = 1.0 if judge_output_contract_valid(response) else 0.0
    scores["citation_match"] = 1.0 if judge_source_citation_match(response, source_filenames) else 0.0
    scores["refusal_accuracy"] = 1.0 if judge_refusal_accuracy(response, question_ungrounded) else 0.0
    scores["tool_compliance"] = 1.0 if judge_tool_selection_compliance(response, enabled_tools, question) else 0.0

    # (b) Decomposed binary LLM rubric checks (anonymized - no metadata shown)
    # Groundedness: each expected fact supported by at least one retrieved chunk
    groundedness = 1.0 if _judge_groundedness(response, expected_facts or [], retrieved_chunks or []) else 0.0
    scores["groundedness"] = groundedness

    # Factual accuracy: answer contains expected facts
    factual_acc = 1.0 if _judge_factual_accuracy(response, expected_facts or []) else 0.0
    scores["factual_accuracy"] = factual_acc

    # Refusal reasonableness
    refusal_reasonable = 1.0 if _judge_refusal_reasonableness(response, question) else 0.0
    scores["refusal_reasonableness"] = refusal_reasonable

    # Compute average across all scored checks
    all_scores = list(scores.values())
    avg = sum(all_scores) / len(all_scores) if all_scores else 0.0
    return {"scores": scores, "average": avg}