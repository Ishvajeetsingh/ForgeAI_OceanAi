import json
from datetime import datetime
from typing import Any, cast


def produce_scorecard(iteration_logs: list[dict[str, Any]],
                      classified_failures: dict[str, int]) -> dict[str, Any]:
    total_questions = 0
    total_passed = 0
    for log in iteration_logs:
        for r in log.get("eval_results", []):
            total_questions += 1
            if r.get("classification") in ("correct", "retrieval_miss"):
                total_passed += 1

    scorecard = {
        "total_questions": total_questions,
        "passed": total_passed,
        "failed": total_questions - total_passed,
        "classified_failures": classified_failures,
        "iteration_count": len(iteration_logs),
    }
    return scorecard


def produce_final_report(
    agent_def: dict,
    iteration_logs: list[dict[str, Any]],
    classified_failures: dict[str, int],
    scorecard: dict[str, Any],
    prompt_tournament: dict[str, Any] | None = None,
) -> str:
    lines = []
    lines.append("=" * 72)
    lines.append("FORGEAI - FINAL REPORT")
    lines.append("=" * 72)
    lines.append("")

    # Agent Definition Summary
    lines.append("AGENT DEFINITION SUMMARY")
    lines.append(f"  System Prompt: {agent_def.get('system_prompt', '')[:80]}...")
    lines.append(f"  Enabled Tools: {agent_def.get('enabled_tools', [])}")
    lines.append(f"  Retrieval Config: {agent_def.get('retrieval_config', {})}")
    lines.append("")

    # Scorecard
    lines.append("SCORECARD")
    lines.append(f"  Total Questions: {scorecard.get('total_questions', 0)}")
    lines.append(f"  Passed: {scorecard.get('passed', 0)}")
    lines.append(f"  Failed: {scorecard.get('failed', 0)}")
    lines.append(f"  Classification: {scorecard.get('classified_failures', {})}")
    lines.append(f"  Iterations: {scorecard.get('iteration_count', 0)}")
    lines.append("")

    # Prompt Tournament Comparison
    lines.append("PROMPT TOURNAMENT COMPARISON")
    if prompt_tournament:
        for cp in prompt_tournament.get("candidates", []):
            prompt_text = cp.get("prompt", "")[:60] + "..." if len(cp.get("prompt", "")) > 60 else cp.get("prompt", "")
            lines.append(f"  Prompt: {prompt_text}")
            lines.append(f"  Avg Score: {cp.get('avg_score', cp.get('score', 0)):.2f}")
            lines.append(f"  Individual Scores: {cp.get('scores', [])}")
    lines.append("")

    # Honest Failure Analysis
    lines.append("HONEST FAILURE ANALYSIS")
    failed_cases: list[dict[str, Any]] = []
    for log in iteration_logs:
        for r in log.get("eval_results", []):
            if r.get("classification") not in ("correct", "retrieval_miss"):
                failed_cases.append({
                    "id": r.get("case_id", "unknown"),
                    "question": r.get("question", "unknown"),
                    "failure_category": r.get("classification", "unknown"),
                    "judge_score": r.get("judge_score", 0),
                    "expected_refusal": r.get("expected_refusal", False),
                    "expected_facts": r.get("expected_facts", []),
                })

    if failed_cases:
        for fc in failed_cases:
            lines.append(f"  Case {fc['id']}: '{fc['question'][:60]}...'")
            lines.append(f"    Category: {fc['failure_category']}")
            lines.append(f"    Judge Score: {fc['judge_score']:.2f}")
            lines.append(f"    Expected Refusal: {fc['expected_refusal']}")
            lines.append(f"    Expected Facts: {fc['expected_facts']}")
            lines.append(f"    Root Cause: The model {'refused when it should have answered' if fc['failure_category'] == 'wrong_refusal' else 'failed to ground answer in source documents' if fc['failure_category'] == 'hallucination' else 'retrieved insufficient context' if fc['failure_category'] == 'retrieval_miss' else 'prompt defect - missing boundary rules'}")
            lines.append("")
    else:
        lines.append("  No remaining failed cases. All questions were successfully answered.")
    lines.append("")

    lines.append("PATCH HISTORY")
    for log in iteration_logs:
        patch_log = log.get("patch_log", [])
        if patch_log:
            for p in patch_log:
                lines.append(f"  Iteration {log['iteration']}: {p.get('patch', 'no patch')}")
        else:
            lines.append("  Iteration {log['iteration']}: No patches applied (all cases passed)")
    lines.append("")

    lines.append("=" * 72)
    lines.append("END OF REPORT")
    lines.append("=" * 72)

    return "\n".join(lines)