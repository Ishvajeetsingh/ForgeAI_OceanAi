from typing import Any, cast

import json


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


def run_judge(response: dict[str, Any], source_filenames: set[str], question_ungrounded: bool, enabled_tools: list[str], question: str) -> dict[str, Any]:
    scores: dict[str, float] = {}

    scores["output_contract"] = 1.0 if judge_output_contract_valid(response) else 0.0
    scores["citation_match"] = 1.0 if judge_source_citation_match(response, source_filenames) else 0.0
    scores["refusal_accuracy"] = 1.0 if judge_refusal_accuracy(response, question_ungrounded) else 0.0
    scores["tool_compliance"] = 1.0 if judge_tool_selection_compliance(response, enabled_tools, question) else 0.0

    avg = sum(scores.values()) / len(scores) if scores else 0.0
    return {"scores": scores, "average": avg}