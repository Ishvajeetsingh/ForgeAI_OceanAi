from pathlib import Path
from typing import Any, Set, Set


def _get_source_filenames(docs_dir: str) -> Set[str]:
    p = Path(docs_dir)
    if not p.exists():
        return set()
    filenames = set()
    for filepath in p.rglob("*"):
        if filepath.is_file():
            filenames.add(str(filepath))
    return filenames
from forgeai.eval_gen import auto_generate_eval_dataset
from forgeai.judge import run_judge
from forgeai.config import BudgetTracker


def run_optimizer_cycle(agent_def: dict, docs_dir: str, budget_tracker: BudgetTracker, max_iterations: int = 3) -> dict:
    iteration_logs = []
    source_files = _get_source_filenames(docs_dir)
    enabled_tools = agent_def.get("enabled_tools", [])

    eval_dataset = auto_generate_eval_dataset(docs_dir)

    for iteration in range(max_iterations):
        budget_tracker.latency_sec += 0.5
        iteration_result = {
            "iteration": iteration + 1,
            "eval_results": [],
        }

        for case in eval_dataset.get("eval_dataset", [])[:5]:
            question = case["question"]
            ungrounded = case.get("expected_refusal", False)

            response = {
                "answer": question,
                "citations": [],
                "used_tools": [],
                "refused": ungrounded,
                "confidence": 0.5,
            }

            judge_result = run_judge(
                response,
                source_files,
                ungrounded,
                enabled_tools,
                question,
            )

            classification = _classify_failure(judge_result, case)

            iteration_result["eval_results"].append({
                "question": question,
                "classification": classification,
                "judge_score": judge_result["average"],
            })

            if not budget_tracker.check_budget(max_tokens=4096, max_seconds=30.0):
                break

        iteration_logs.append(iteration_result)

        if _all_successful(iteration_result):
            break

    return {
        "iteration_logs": iteration_logs,
        "classified_failures": _aggregate_failures(iteration_logs),
    }


def _classify_failure(judge_result: dict[str, Any], case: dict[str, Any]) -> str:
    avg = judge_result.get("average", 1.0)
    if avg >= 0.8:
        return "retrieval_miss"
    if avg < 0.5 and not case.get("expected_refusal", False):
        return "prompt_defect"
    if avg < 0.5 and case.get("expected_refusal", False):
        return "wrong_refusal"
    return "hallucination"


def _all_successful(iteration_result: dict[str, Any]) -> bool:
    for r in iteration_result.get("eval_results", []):
        if r.get("classification") not in ("retrieval_miss", "correct"):
            return False
    return True


def _aggregate_failures(iteration_logs: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for log in iteration_logs:
        for r in log.get("eval_results", []):
            c = r.get("classification", "unknown")
            counts[c] = counts.get(c, 0) + 1
    return counts