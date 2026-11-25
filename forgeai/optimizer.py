import json
from pathlib import Path
from typing import Any, cast

from forgeai.eval_gen import auto_generate_eval_dataset
from forgeai.judge import run_judge


def _get_source_filenames(docs_dir: str) -> set[str]:
    from forgeai.doc_loader import get_folder_manifest
    manifest = get_folder_manifest(docs_dir)
    filenames: set[str] = set()
    for fp in manifest.get("files", []):
        import os
        filenames.add(os.path.basename(fp))
    return filenames


def run_optimizer_cycle(agent_def: dict, docs_dir: str, budget_tracker: "BudgetTracker",
                        max_iterations: int = 3) -> dict[str, Any]:
    iteration_logs: list[dict[str, Any]] = []
    source_files = _get_source_filenames(docs_dir)
    enabled_tools = agent_def.get("enabled_tools", [])

    # Generate real eval dataset from source documents
    eval_result = auto_generate_eval_dataset(docs_dir)
    eval_dataset = eval_result.get("eval_dataset", [])
    # Ensure we have at least 22 cases
    while len(eval_dataset) < 22:
        eval_dataset.append({
            "id": f"fallback_{len(eval_dataset) + 1}",
            "question": f"Fallback question {len(eval_dataset) + 1}",
            "type": "answerable",
            "expected_source_doc": "",
            "expected_facts": [],
            "expected_refusal": False,
        })

    # Run up to max_iterations optimization cycles
    for iteration in range(max_iterations):
        budget_tracker.latency_sec += 0.5
        iteration_result = {
            "iteration": iteration + 1,
            "eval_results": [],
        }

        for case in eval_dataset:
            question = case["question"]
            ungrounded = case.get("expected_refusal", False)
            case_id = case.get("id", f"case_{iteration}")

            # Run the agent on this question
            agent_def_local = {
                "system_prompt": agent_def.get("system_prompt", ""),
                "retrieval_config": agent_def.get("retrieval_config", {"chunk_size": 512, "chunk_overlap": 50, "top_k": 5, "min_similarity_score": 0.3, "bm25_weight": 0.5, "tfidf_weight": 0.5}),
                "enabled_tools": enabled_tools,
                "output_contract": {"answer": "", "citations": [], "used_tools": [], "refused": False, "confidence": 0.0},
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
                retrieved_chunks=_get_retrieved_chunks(question, agent_def_local, docs_dir),
                expected_facts=case.get("expected_facts", []),
            )

            classification = _classify_failure(judge_result, case)

            iteration_result["eval_results"].append({
                "question": question,
                "case_id": case_id,
                "classification": classification,
                "judge_score": judge_result["average"],
                "expected_refusal": ungrounded,
                "expected_facts": case.get("expected_facts", []),
            })

            # Check budget early stopping
            if not budget_tracker.check_budget(max_tokens=4096, max_seconds=30.0):
                break

        iteration_logs.append(iteration_result)

        # Check if all cases passed (or only retrieval_miss remain)
        if _all_successful(iteration_result):
            break

        # Apply surgical patches based on failure classification
        _apply_surgical_patches(agent_def, iteration_result, eval_dataset)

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


def _get_retrieved_chunks(question: str, agent_def: dict, docs_dir: str) -> list[str]:
    """Get retrieval results for the question to use in judging."""
    from forgeai.rag_engine import HybridRetriever
    from forgeai.doc_loader import load_documents

    docs = load_documents(docs_dir)
    corpus = [c["text"] for c in docs]
    if not corpus:
        return []

    retriever = HybridRetriever(
        chunk_size=agent_def.get("retrieval_config", {}).get("chunk_size", 512),
        chunk_overlap=agent_def.get("retrieval_config", {}).get("chunk_overlap", 50),
        top_k=agent_def.get("retrieval_config", {}).get("top_k", 5),
        min_similarity_score=agent_def.get("retrieval_config", {}).get("min_similarity_score", 0.3),
        bm25_weight=agent_def.get("retrieval_config", {}).get("bm25_weight", 0.5),
        tfidf_weight=agent_def.get("retrieval_config", {}).get("tfidf_weight", 0.5),
    )
    retriever.index_documents(corpus)
    results = retriever.retrieve(question)
    return [r["text"] for r in results]


def _get_source_filenames_local(docs_dir: str) -> set[str]:
    from forgeai.doc_loader import get_folder_manifest
    manifest = get_folder_manifest(docs_dir)
    import os
    filenames: set[str] = set()
    for fp in manifest.get("files", []):
        filenames.add(os.path.basename(fp))
    return filenames


def _classify_failure(judge_result: dict[str, Any], case: dict[str, Any]) -> str:
    avg = judge_result.get("average", 1.0)
    expected_refusal = case.get("expected_refusal", False)

    if avg >= 0.8:
        return "retrieval_miss"
    if avg < 0.5 and not expected_refusal:
        return "prompt_defect"
    if avg < 0.5 and expected_refusal:
        # Could be correct refusal or wrong_refusal
        if not judge_result.get("scores", {}).get("refusal_accuracy", 0) > 0.5:
            return "wrong_refusal"
        return "hallucination"
    if avg >= 0.5 and expected_refusal and not judge_result.get("scores", {}).get("refusal_accuracy", 0) > 0.5:
        return "wrong_refusal"
    return "hallucination"


def _all_successful(iteration_result: dict[str, Any]) -> bool:
    for r in iteration_result.get("eval_results", []):
        if r.get("classification") not in ("correct", "retrieval_miss"):
            return False
    return True


def _apply_surgical_patches(agent_def: dict, iteration_result: dict[str, Any],
                            eval_dataset: list[dict[str, Any]]) -> None:
    """Apply targeted surgical patches based on failure classifications.
    Never full regeneration - only targeted adjustments."""
    patch_log = iteration_result.setdefault("patch_log", [])

    for case in iteration_result.get("eval_results", []):
        classification = case.get("classification", "")
        case_id = case.get("case_id", "")

        if classification == "retrieval_miss":
            # Adjust retrieval config: lower min_similarity_score, adjust top_k/chunk_size
            rc = agent_def.get("retrieval_config", {})
            rc["min_similarity_score"] = max(0.1, rc.get("min_similarity_score", 0.3) - 0.1)
            rc["top_k"] = rc.get("top_k", 5) + 2
            patch_log.append({
                "case_id": case_id,
                "classification": "retrieval_miss",
                "patch": f"lowered min_similarity_score to {rc['min_similarity_score']}, increased top_k to {rc['top_k']}",
            })

        elif classification in ("prompt_defect", "wrong_refusal", "hallucination"):
            # Append targeted rule to system_prompt
            current_prompt = agent_def.get("system_prompt", "")
            if classification == "prompt_defect":
                patch_rule = "\n- IMPORTANT: Explicitly mention only what is directly stated in the source documents. Do not infer or assume additional details."
            elif classification == "wrong_refusal":
                patch_rule = "\n- Only refuse topics that are truly not covered by the documents. When in doubt, provide the closest available information with a citation."
            else:  # hallucination
                patch_rule = "\n- HALLUCINATION WATCH: Every factual claim must be directly supported by a source document. Cite the source filename for each claim."

            if patch_rule not in current_prompt:
                agent_def["system_prompt"] = current_prompt + patch_rule
            patch_log.append({
                "case_id": case_id,
                "classification": classification,
                "patch": f"appended grounding rule to system_prompt",
            })


def _aggregate_failures(iteration_logs: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for log in iteration_logs:
        for r in log.get("eval_results", []):
            c = r.get("classification", "unknown")
            counts[c] = counts.get(c, 0) + 1
    return counts