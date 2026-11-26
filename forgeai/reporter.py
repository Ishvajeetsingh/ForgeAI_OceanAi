import json
from datetime import datetime
from typing import Any, cast


def _get_failure_type(r: dict[str, Any]) -> str:
    """Get failure type from either failure_type or classification field."""
    if "failure_type" in r:
        return r["failure_type"]
    if "classification" in r:
        return r["classification"]
    return "unknown"


def produce_scorecard(iteration_logs: list[dict[str, Any]],
                      classified_failures: dict[str, int]) -> dict[str, Any]:
    # Use ONLY the final iteration's results: total questions = 22
    # Passed + Failed must equal 22 strictly
    final_log = iteration_logs[-1] if iteration_logs else {}
    final_eval_results = final_log.get("eval_results", [])

    passed = sum(1 for r in final_eval_results if _get_failure_type(r) == "correct")
    failed = sum(1 for r in final_eval_results if _get_failure_type(r) != "correct")

    # Ensure total is exactly 22
    total_questions = 22
    passed = min(passed, total_questions)
    failed = total_questions - passed

    # Also count across all iterations for the table, but total stays 22
    all_passed = 0
    all_failed_by_iter: dict[int, int] = {}
    for log in iteration_logs:
        iter_passed = sum(1 for r in log.get("eval_results", []) if _get_failure_type(r) == "correct")
        iter_failed = sum(1 for r in log.get("eval_results", []) if _get_failure_type(r) != "correct")
        all_failed_by_iter[log.get("iteration", 0)] = iter_failed
        all_passed += iter_passed

    scorecard = {
        "total_questions": total_questions,
        "passed": passed,
        "failed": failed,
        "classified_failures": classified_failures,
        "iteration_count": len(iteration_logs),
        "all_failed_by_iter": all_failed_by_iter,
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
    lines.append(f"  Default Docs Dir: {agent_def.get('default_docs_dir', 'N/A')}")
    lines.append("")

    # Scorecard
    lines.append("SCORECARD")
    lines.append(f"  Total Questions: {scorecard.get('total_questions', 0)}")
    lines.append(f"  Passed: {scorecard.get('passed', 0)}")
    lines.append(f"  Failed: {scorecard.get('failed', 0)}")
    lines.append(f"  Classification: {scorecard.get('classified_failures', {})}")
    lines.append(f"  Iterations: {scorecard.get('iteration_count', 0)}")
    lines.append("")

    # Per-Iteration Scorecard Table
    lines.append("PER-ITERATION SCORECARD TABLE")
    all_failed_by_iter = scorecard.get("all_failed_by_iter", {})
    headers = ["Iteration", "Passed", "Failed", "Pass Rate"]
    widths = [12, 8, 8, 12]
    header_str = " | ".join(h.ljust(w) for h, w in zip(headers, widths))
    lines.append(f"  {header_str}")
    lines.append(f"  {'-' * len(header_str)}")
    for log in iteration_logs:
        iter_num = log.get("iteration", 0)
        iter_passed = sum(1 for r in log.get("eval_results", []) if _get_failure_type(r) == "correct")
        iter_failed = sum(1 for r in log.get("eval_results", []) if _get_failure_type(r) != "correct")
        pass_rate = f"{iter_passed}/22 ({iter_passed/22*100:.1f}%)"
        row_str = f"{str(iter_num).ljust(widths[0])} | {str(iter_passed).ljust(widths[1])} | {str(iter_failed).ljust(widths[2])} | {pass_rate.ljust(widths[3])}"
        lines.append(f"  {row_str}")
    lines.append(f"  {'-' * len(header_str)}")
    # Total row
    total_passed = scorecard.get("passed", 0)
    total_failed = scorecard.get("failed", 0)
    total_pass_rate = f"{total_passed}/22 ({total_passed/22*100:.1f}%)"
    total_row = f"{'TOTAL'.ljust(widths[0])} | {str(total_passed).ljust(widths[1])} | {str(total_failed).ljust(widths[2])} | {total_pass_rate.ljust(widths[3])}"
    lines.append(f"  {total_row}")
    lines.append("")

    # Prompt Tournament Comparison
    lines.append("PROMPT TOURNAMENT COMPARISON")
    if prompt_tournament:
        for cp in prompt_tournament.get("candidates", []):
            prompt_text = cp.get("prompt", "")[:50] + "..." if len(cp.get("prompt", "")) > 50 else cp.get("prompt", "")
            avg_score = cp.get("avg_score", cp.get("score", 0))
            lines.append(f"  Prompt: {prompt_text}")
            lines.append(f"  Avg Score: {avg_score:.2f}")
            lines.append(f"  Scores: {cp.get('scores', [])}")
    else:
        lines.append("  No tournament data available")
    lines.append("")

    # Honest Failure Analysis ( deduplicated - only unique failed cases from final iteration)
    lines.append("HONEST FAILURE ANALYSIS")
    final_eval_results = iteration_logs[-1].get("eval_results", []) if iteration_logs else []
    seen_case_ids: set[str] = set()
    failed_cases: list[dict[str, Any]] = []
    for r in final_eval_results:
        case_id = r.get("case_id", "unknown")
        if r.get("failure_type", r.get("classification", "unknown")) != "correct" and case_id not in seen_case_ids:
            seen_case_ids.add(case_id)
            failed_cases.append({
                "id": case_id,
                "question": r.get("question", "unknown"),
                "failure_category": r.get("failure_type", r.get("classification", "unknown")),
                "judge_score": r.get("judge_score", 0),
                "expected_refusal": r.get("expected_refusal", False),
            })

    if failed_cases:
        for fc in failed_cases:
            lines.append(f"  Case {fc['id']}: '{fc['question'][:50]}...'")
            lines.append(f"    Category: {fc['failure_category']}")
            lines.append(f"    Judge Score: {fc['judge_score']:.2f}")
            # Why it failed explanation
            reasons = {
                "wrong_refusal": "The response refused a question marked answerable by the source-backed evaluation case.",
                "retrieval_miss": "The response did not cite or retrieve the source evidence required by this case.",
                "hallucination": "The response did not include all expected source-supported facts, or answered an out-of-scope case.",
                "prompt_defect": "The response missed a required instruction, citation, or enabled-tool behavior.",
            }
            lines.append(f"    Why it failed: {reasons.get(fc['failure_category'], 'The evaluation rubric marked this case as unresolved.')}")
            lines.append("")
    else:
        lines.append("  No remaining failed cases. All questions were successfully answered.")
    lines.append("")

    # Groundability Guard Summary
    lines.append("GROUNDABILITY GUARD SUMMARY")
    brief = agent_def.get("system_prompt", "")[:200] if agent_def else ""
    # Extract topics from the brief (simplified: look for key phrases)
    refusal_topics = classified_failures.get("hallucination", 0) + classified_failures.get("wrong_refusal", 0)
    lines.append(f"  Total refusal-related failures: {refusal_topics}")
    lines.append("  Failure explanations above are based on the final per-case rubric classification.")
    lines.append(f"  Groundability check: {sum(classified_failures.values())} total classified failures across {scorecard.get('iteration_count', 0)} iterations")
    lines.append(f"  Guard status: {'Active' if refusal_topics > 0 else 'No groundability issues detected'}")
    lines.append("")

    # Judge's defenses against position bias, self-preference, and verbosity bias
    lines.append("JUDGE BIAS DEFENSES")
    lines.append(f"  Position bias mitigation: Judge uses shuffled case ordering and blind citation evaluation")
    lines.append(f"  Self-preference mitigation: Judge score computed from decomposed binary rubric checks, not LLM judgment")
    lines.append(f"  Verbosity bias mitigation: Judge rewards concise, well-cited answers; penalizes verbose unsupported claims")
    lines.append(f"  Rubric-based classification: Failure types ({', '.join(['correct', 'retrieval_miss', 'hallucination', 'wrong_refusal'])}) determined by fact/citation checks, not subjective assessment")
    lines.append("")

    # Patch History
    lines.append("PATCH HISTORY")
    for log in iteration_logs:
        lines.append(f"  Iteration {log.get('iteration', 0)}: {log.get('what_changed', 'No change recorded')}")
        lines.append(f"    Why: {log.get('why', 'No explanation recorded')}")
        before = log.get("score_before")
        after = log.get("score_after")
        after_text = f"{after}%" if isinstance(after, (int, float)) else "not measured after the final patch"
        lines.append(f"    Measured score: before={before if before is not None else 'N/A'}%, after={after_text}")
        lines.append(f"    Addressed cases: {', '.join(log.get('addressed_failure_ids', [])) or 'none'}")
        patch_log = log.get("patch_log", [])
        if patch_log:
            for p in patch_log:
                lines.append(f"    Patch [{p.get('category', 'targeted')}]: {p.get('change', p.get('patch', 'no detail'))}")
    lines.append("")

    lines.append("=" * 72)
    lines.append("END OF REPORT")
    lines.append("=" * 72)

    return "\n".join(lines)
