import json
from pathlib import Path
from typing import Any, cast

from forgeai.eval_gen import auto_generate_eval_dataset
from forgeai.judge import run_judge, _check_refusal_match


def _get_source_filenames(docs_dir: str) -> set[str]:
    from forgeai.doc_loader import get_folder_manifest
    manifest = get_folder_manifest(docs_dir)
    filenames: set[str] = set()
    for fp in manifest.get("files", []):
        import os
        filenames.add(os.path.basename(fp))
    return filenames


def run_optimizer_cycle(agent_def: dict, docs_dir: str, budget_tracker: "BudgetTracker",
                        max_iterations: int = 3,
                        requirements: dict[str, Any] | None = None) -> dict[str, Any]:
    iteration_logs: list[dict[str, Any]] = []
    enabled_tools = agent_def.get("enabled_tools", [])

    # Save default_docs_dir in agent_definition for runner/app auto-load
    if "default_docs_dir" not in agent_def:
        agent_def["default_docs_dir"] = docs_dir

    # Generate real eval dataset from source documents
    eval_result = auto_generate_eval_dataset(docs_dir, enabled_tools=enabled_tools,
                                             requirements=requirements)
    eval_dataset = eval_result.get("eval_dataset", [])
    if not eval_dataset:
        raise ValueError(f"No grounded evaluation questions could be generated from {docs_dir}")

    max_iterations = max(1, min(int(max_iterations), 3))
    # Every score_after is the next iteration's measured score, not a guess
    # based on mutating configuration after the score was already computed.
    for iteration in range(max_iterations):
        budget_tracker.latency_sec += 0.5
        iteration_result = {
            "iteration": iteration + 1,
            "iteration_label": f"Iteration {iteration + 1}",
            "what_changed": "",
            "why": "",
            "addressed_failure_ids": [],
            "score_before": 0.0,
            "score_after": None,
            "eval_results": [],
        }

        for case in eval_dataset:
            question = case["question"]
            ungrounded = case.get("expected_refusal", False)
            case_id = case.get("id", f"case_{iteration}")

            # Run the agent on this question
            agent_def_local = {
                "system_prompt": agent_def.get("system_prompt", ""),
                "retrieval_config": agent_def.get("retrieval_config", {"chunk_size": 512, "chunk_overlap": 50, "top_k": 3, "min_similarity_score": 0.35, "bm25_weight": 0.5, "tfidf_weight": 0.5}),
                "enabled_tools": enabled_tools,
                "output_contract": {"answer": "", "citations": [], "used_tools": [], "refused": False, "confidence": 0.0},
                "default_docs_dir": docs_dir,
            }

            result = _run_agent_on_question(question, agent_def_local, docs_dir)

            # Judge the result with retrieved chunks and expected facts
            source_filenames_local = _get_source_filenames_local(docs_dir)
            judge_result = run_judge(
                result,
                source_filenames_local,
                ungrounded,
                enabled_tools,
                question,
                retrieved_chunks=_get_retrieved_chunks(question, agent_def_local, docs_dir,
                                                       result.get("citations", [])),
                expected_facts=case.get("expected_facts", []),
                expected_tools=case.get("expected_tools", []),
                expected_source_doc=case.get("expected_source_doc", ""),
            )

            # Use the new refusal classification from judge
            refusal_category = judge_result.get("refusal_category", "unknown")

            # Map refusal category to valid failure type
            if refusal_category == "correct_refusal":
                failure_type = "correct"
            elif refusal_category == "hallucination":
                failure_type = "hallucination"
            elif refusal_category == "wrong_refusal":
                failure_type = "wrong_refusal"
            elif refusal_category == "refusal_accuracy_checked":
                failure_type = _classify_failure(judge_result, case)
            else:
                failure_type = "retrieval_miss"

            iteration_result["eval_results"].append({
                "question": question,
                "case_id": case_id,
                "failure_type": failure_type,
                "judge_score": judge_result["average"],
                "expected_refusal": ungrounded,
                "expected_facts": case.get("expected_facts", []),
            })

        eval_results = iteration_result["eval_results"]
        total = len(eval_results)
        pass_before = (sum(1 for r in eval_results if r.get("failure_type") == "correct")
                       / total * 100) if total else 0.0
        iteration_result["score_before"] = round(pass_before, 2)

        failures = [r for r in eval_results if r.get("failure_type") in
                    {"wrong_refusal", "retrieval_miss", "prompt_defect", "hallucination"}]
        should_continue = pass_before < 85.0 and iteration + 1 < max_iterations
        if pass_before < 85.0 and failures:
            patches = _apply_surgical_patches(agent_def, failures, iteration=iteration + 1)
            iteration_result["addressed_failure_ids"] = [r.get("case_id") for r in failures]
            iteration_result["patch_log"] = patches
            iteration_result["what_changed"] = "; ".join(p["change"] for p in patches) or "No applicable surgical patch"
            iteration_result["why"] = (
                "Applied patches for the measured failure categories; the next iteration will validate their effect."
                if should_continue else
                "Applied final-iteration patches for the measured failure categories. No subsequent iteration was available to validate these changes."
            )
        elif pass_before >= 85.0:
            iteration_result["what_changed"] = "No patch; measured pass rate met the 85% threshold."
            iteration_result["why"] = ("The first pass met the target; a second measured pass will confirm the result."
                                        if iteration == 0 else
                                        "The measured pass rate met or exceeded 85% on confirmation; optimization stopped.")
        else:
            iteration_result["what_changed"] = "No patch categories were identified."
            iteration_result["why"] = "The remaining cases did not map to a supported failure category."

        iteration_logs.append(iteration_result)
        if iteration_logs[:-1]:
            iteration_logs[-2]["score_after"] = iteration_result["score_before"]
        if pass_before >= 85.0 and iteration > 0:
            break

    if iteration_logs and iteration_logs[-1]["score_after"] is None and not iteration_logs[-1].get("patch_log"):
        iteration_logs[-1]["score_after"] = iteration_logs[-1]["score_before"]

    classified_failures = _aggregate_failures(iteration_logs)

    return {
        "iteration_logs": iteration_logs,
        "classified_failures": classified_failures,
        "eval_dataset": { "eval_dataset": eval_dataset },
    }


def _run_agent_on_question(question: str, agent_def: dict, docs_dir: str) -> dict[str, Any]:
    """Run the agent (via runner) on a single question."""
    from forgeai.runner import run_retrieval_and_tools
    return run_retrieval_and_tools(question, agent_def, docs_dir)


def _get_retrieved_chunks(question: str, agent_def: dict, docs_dir: str,
                          citations: list[str] | None = None) -> list[str]:
    """Return the actual cited source text used by the runner for judging."""
    import os
    import re
    from forgeai.doc_loader import load_documents
    wanted = {os.path.basename(str(c)) for c in (citations or [])}
    part_match = re.search(r"\bPART[- ]\d+\b", question, re.IGNORECASE)
    part_id = part_match.group(0).replace(" ", "-").upper() if part_match else None
    selected = []
    for doc in load_documents(docs_dir):
        if os.path.basename(str(doc.get("source", ""))) not in wanted:
            continue
        if part_id and str(doc.get("source", "")).lower().endswith(".csv") and part_id not in doc.get("text", "").upper():
            continue
        selected.append(doc["text"])
    return selected


def _get_source_filenames_local(docs_dir: str) -> set[str]:
    from forgeai.doc_loader import get_folder_manifest
    manifest = get_folder_manifest(docs_dir)
    import os
    filenames: set[str] = set()
    for fp in manifest.get("files", []):
        filenames.add(os.path.basename(fp))
    return filenames


def _classify_failure(judge_result: dict[str, Any], case: dict[str, Any]) -> str:
    """
    Classify failure using the new judge refusal categories.
    Returns one of: retrieval_miss, prompt_defect, hallucination, wrong_refusal
    """
    refusal_category = judge_result.get("refusal_category", "unknown")
    expected_refusal = case.get("expected_refusal", False)
    avg = judge_result.get("average", 1.0)

    # Map refusal categories to failure types
    if refusal_category == "correct_refusal":
        return "correct"
    if refusal_category == "hallucination":
        return "hallucination"
    if refusal_category == "wrong_refusal":
        return "wrong_refusal"
    if refusal_category == "refusal_accuracy_checked":
        scores = judge_result.get("scores", {})
        if all(scores.get(key, 0) >= 1.0 for key in
               ("citation_match", "tool_compliance", "groundedness", "factual_accuracy", "refusal_reasonableness")):
            return "correct"
        if scores.get("groundedness", 0) == 0 or scores.get("citation_match", 0) == 0:
            return "retrieval_miss"
        if scores.get("factual_accuracy", 0) == 0:
            return "hallucination"
        if scores.get("tool_compliance", 0) == 0 or avg < 0.70:
            return "prompt_defect"
        return "correct"

    # Fallback classification based purely on avg and expected_refusal
    if avg >= 0.8:
        return "retrieval_miss"
    if avg >= 0.5:
        if expected_refusal:
            return "hallucination"
        return "prompt_defect"
    # avg < 0.5
    if expected_refusal:
        if not judge_result.get("scores", {}).get("refusal_accuracy", 0) > 0.5:
            return "wrong_refusal"
        return "hallucination"
    return "prompt_defect"


def _all_successful(iteration_result: dict[str, Any]) -> bool:
    eval_results = iteration_result.get('eval_results', [])
    total = len(eval_results)
    if total == 0:
        return True
    # Count cases with judge_score >= 0.70 as 'passing'
    passing = sum(1 for r in eval_results if r.get('failure_type') == 'correct')
    pass_rate = passing / total
    return pass_rate >= 0.85
def _apply_surgical_patches(agent_def: dict, failures: list[dict[str, Any]], iteration: int = 1) -> list[dict[str, Any]]:
    """Patch retrieval or prompt behavior once for each measured failure class."""
    categories = {r.get("failure_type") for r in failures}
    patches: list[dict[str, Any]] = []
    rc = agent_def.setdefault("retrieval_config", {})
    prompt = agent_def.get("system_prompt", "")

    if "retrieval_miss" in categories:
        old = {k: rc.get(k) for k in ("top_k", "min_similarity_score", "bm25_weight", "tfidf_weight")}
        rc["top_k"] = min(12, int(rc.get("top_k", 5)) + 2)
        rc["min_similarity_score"] = max(0.0, float(rc.get("min_similarity_score", 0.3)) - 0.05)
        bm25 = float(rc.get("bm25_weight", 0.5))
        tfidf = float(rc.get("tfidf_weight", 0.5))
        rc["bm25_weight"], rc["tfidf_weight"] = max(0.2, bm25 - 0.05), min(0.8, tfidf + 0.05)
        patches.append({"category": "retrieval_miss", "before": old,
                        "after": {k: rc.get(k) for k in old},
                        "change": "Raised top_k, eased the relevance threshold, and shifted hybrid weight slightly toward TF-IDF."})

    changed_rules = []
    revisions = {
        1: {
            "wrong_refusal": "- Treat a retrieved passage as in-scope evidence when it answers the user's intent, even if the question uses different terminology.",
            "prompt_defect": "- State the requested quantities, dates, and conditions explicitly, then attach the supporting filename to each factual answer.",
            "hallucination": "- Do not fill missing values by analogy; identify the missing source or tool evidence and refuse unsupported details.",
        },
        2: {
            "wrong_refusal": "- When evidence covers part of a request, answer that supported part and clearly name only the remaining information that is absent.",
            "prompt_defect": "- Check the requested output against retrieved facts and successful tool results before responding; keep citations aligned to those sources.",
            "hallucination": "- Verify every number against the retrieved passage or tool result before including it; omit and explain any unverified number.",
        },
        3: {
            "wrong_refusal": "- Before refusing, re-check the most relevant retrieved source for a direct or equivalent answer to the user's question.",
            "prompt_defect": "- Make each answer complete for the user's requested fields and include only files that support those fields.",
            "hallucination": "- If source evidence conflicts or is incomplete, describe the limitation and do not resolve it with an assumption.",
        },
    }
    rules = revisions[min(max(iteration, 1), 3)]
    for category in ("wrong_refusal", "prompt_defect", "hallucination"):
        rule = rules[category]
        if category in categories:
            prompt += "\n" + rule
            changed_rules.append(category)
    if changed_rules:
        agent_def["system_prompt"] = prompt
        patches.append({"category": ",".join(changed_rules),
                        "change": f"Iteration {iteration}: added targeted grounding, citation, and refusal rules for " + ", ".join(changed_rules) + "."})
    return patches


def _aggregate_failures(iteration_logs: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for log in iteration_logs:
        for r in log.get("eval_results", []):
            c = r.get("failure_type", "unknown")
            if c not in ("correct", "unknown"):
                counts[c] = counts.get(c, 0) + 1
    return counts
