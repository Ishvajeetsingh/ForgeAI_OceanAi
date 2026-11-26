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


def _check_refusal_match(expected_refusal: bool, agent_refused: bool) -> str:
    """
    Proper refusal classification:
    - expected_refusal=True, agent_refused=True     -> 'correct_refusal' (pass)
    - expected_refusal=True, agent_refused=False    -> 'hallucination' (FAIL: answered ungrounded question)
    - expected_refusal=False, agent_refused=True    -> 'wrong_refusal' (FAIL: refused answerable question)
    - expected_refusal=False, agent_refused=False   -> 'refusal_accuracy_checked' (continue to facts/citation check)
    """
    if expected_refusal is True and agent_refused is True:
        return "correct_refusal"
    if expected_refusal is True and agent_refused is False:
        return "hallucination"
    if expected_refusal is False and agent_refused is True:
        return "wrong_refusal"
    if expected_refusal is False and agent_refused is False:
        return "refusal_accuracy_checked"
    return "unknown"


def _classify_by_facts_and_citations(response: dict[str, Any], expected_facts: list[str],
                                      source_filenames: set[str], enabled_tools: list[str] | None = None,
                                      question: str = "") -> str:
    """
    When refusal is not the issue, classify based on factual accuracy and citation compliance.
    Returns: 'correct', 'retrieval_miss', 'prompt_defect', or 'hallucination'
    """
    # Check citation match
    citations_match = judge_source_citation_match(response, source_filenames)

    # Check factual accuracy against expected facts
    has_expected_facts = bool(expected_facts)
    factual_ok = True
    if has_expected_facts:
        answer = response.get("answer", "").lower()
        for fact in expected_facts:
            fact_lower = fact.lower()
            if fact_lower not in answer:
                factual_ok = False
                break

    # Check tool compliance
    tool_compliance = True
    if enabled_tools:
        used = set(response.get("used_tools", []))
        allowed = set(enabled_tools)
        tool_compliance = all(t in allowed for t in used)

    # Classification logic
    if not citations_match:
        return "retrieval_miss"  # Citing wrong/filenames

    if not factual_ok and has_expected_facts:
        if not tool_compliance:
            return "prompt_defect"  # Missing facts + wrong tools
        return "hallucination"  # Facts not in answer

    if not tool_compliance and not has_expected_facts:
        return "prompt_defect"  # Wrong tools for the question

    # All checks passed
    return "correct"


def judge_refusal_accuracy(response: dict[str, Any], question_ungrounded: bool) -> bool:
    """Deprecated: use _check_refusal_match instead for proper classification."""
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


def _judge_refusal_reasonableness(response: dict[str, Any], expected_refusal: bool) -> bool:
    """A refusal is reasonable exactly when the case is marked out of scope."""
    return bool(response.get("refused", False)) == bool(expected_refusal)


def run_judge(response: dict[str, Any], source_filenames: set[str], question_ungrounded: bool,
              enabled_tools: list[str], question: str, retrieved_chunks: list[str] | None = None,
              expected_facts: list[str] | None = None,
              expected_tools: list[str] | None = None,
              expected_source_doc: str = "") -> dict[str, Any]:
    scores: dict[str, float] = {}

    # (a) Deterministic checks
    scores["output_contract"] = 1.0 if judge_output_contract_valid(response) else 0.0
    citations = response.get("citations", [])
    citation_present = bool(citations) or question_ungrounded
    cited_names = {str(c) for c in citations if isinstance(c, str)}
    expected_source_match = not expected_source_doc or expected_source_doc in cited_names
    scores["citation_match"] = 1.0 if (citation_present and expected_source_match
                                       and judge_source_citation_match(response, source_filenames)) else 0.0

    # Use proper refusal classification instead of the old boolean check
    expected_refusal = question_ungrounded
    agent_refused = response.get("refused", False)
    refusal_classification = _check_refusal_match(expected_refusal, agent_refused)
    scores["refusal_accuracy"] = 1.0 if refusal_classification in ("correct_refusal", "refusal_accuracy_checked") else 0.0
    scores["refusal_category"] = refusal_classification  # Store for optimizer to use

    used_tools = set(response.get("used_tools", []))
    expected_tools = set(expected_tools or [])
    tools_valid = judge_tool_selection_compliance(response, enabled_tools, question)
    tools_valid = tools_valid and expected_tools.issubset(used_tools)
    scores["tool_compliance"] = 1.0 if tools_valid else 0.0

    # (b) Decomposed binary LLM rubric checks (anonymized - no metadata shown)
    # Groundedness: each expected fact supported by at least one retrieved chunk
    groundedness = 1.0 if _judge_groundedness(response, expected_facts or [], retrieved_chunks or []) else 0.0
    scores["groundedness"] = groundedness

    # Factual accuracy: answer contains expected facts
    factual_acc = 1.0 if _judge_factual_accuracy(response, expected_facts or []) else 0.0
    scores["factual_accuracy"] = factual_acc

    # Refusal reasonableness (only relevant when refusal_accuracy is "refusal_accuracy_checked")
    refusal_reasonable = 1.0 if _judge_refusal_reasonableness(response, expected_refusal) else 0.0
    scores["refusal_reasonableness"] = refusal_reasonable

    # Compute average across all numeric scored checks
    numeric_scores = list(scores.values())
    numeric_scores = [s for s in numeric_scores if isinstance(s, (int, float))]
    avg = sum(numeric_scores) / len(numeric_scores) if numeric_scores else 0.0
    return {"scores": scores, "average": avg, "refusal_category": refusal_classification}
