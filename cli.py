import argparse
import json
import os
import sys
from pathlib import Path

from forgeai.intake import run_intake_brief
from forgeai.generator import generate_agent_definition
from forgeai.optimizer import run_optimizer_cycle
from forgeai.reporter import produce_scorecard, produce_final_report
from forgeai.config import BudgetTracker


def cmd_build(args):
    brief = args.brief
    docs_dir = args.docs
    out_dir = args.out
    unattended = args.unattended
    max_iters = args.max_iters

    if unattended:
        brief = f"{brief} User is unavailable, use unattended mode."

    # Intake: reads brief + folder manifest, verifies groundability
    intake_result = run_intake_brief(brief, docs_dir, unattended=unattended)
    answers = intake_result["answers"]
    groundability = intake_result.get("groundability_report", {})
    groundability_json = {
        key: sorted(value) if isinstance(value, set) else value
        for key, value in groundability.items()
    }
    requirements = {
        **intake_result["requirements"],
        "groundability_report": groundability_json,
        "must_refuse_topics": groundability_json.get("must_refuse_topics", []),
    }

    # Generator: creates agent_definition.json via Prompt Tournament
    agent_def, tournament_log = generate_agent_definition(brief, docs_dir)
    # Save default_docs_dir in agent_definition for runner/app auto-fill
    if "default_docs_dir" not in agent_def:
        agent_def["default_docs_dir"] = docs_dir

    # Optimizer: runs evals -> classifies failures -> surgical patches (max 3 iterations)
    budget_tracker = BudgetTracker()
    opt_result = run_optimizer_cycle(agent_def, docs_dir, budget_tracker,
                                     max_iterations=max_iters, requirements=requirements)

    iteration_logs = opt_result.get("iteration_logs", [])
    classified_failures = opt_result.get("classified_failures", {})

    # Produce scorecard and final report
    scorecard = produce_scorecard(iteration_logs, classified_failures)
    final_report = produce_final_report(
        agent_def, iteration_logs, classified_failures, scorecard, tournament_log
    )

    Path(out_dir).mkdir(parents=True, exist_ok=True)

    with open(os.path.join(out_dir, "requirements.json"), "w") as f:
        json.dump(requirements, f, indent=2)

    with open(os.path.join(out_dir, "prompt_tournament.json"), "w") as f:
        json.dump(tournament_log, f, indent=2)

    with open(os.path.join(out_dir, "agent_definition.json"), "w") as f:
        json.dump(agent_def, f, indent=2)

    with open(os.path.join(out_dir, "eval_dataset.json"), "w") as f:
        json.dump(opt_result.get("eval_dataset", {}), f, indent=2)

    with open(os.path.join(out_dir, "iteration_logs.json"), "w") as f:
        json.dump(iteration_logs, f, indent=2)

    with open(os.path.join(out_dir, "scorecard.json"), "w") as f:
        json.dump(scorecard, f, indent=2)

    with open(os.path.join(out_dir, "FINAL_REPORT.md"), "w") as f:
        f.write(final_report)

    print(f"Build complete. Output saved to {out_dir}")


def cmd_build_simple(brief: str, docs_dir: str, unattended: bool = False) -> None:
    """Streamlit entry point using the same pipeline as the CLI build."""
    source_name = Path(docs_dir).parent.name.casefold()
    output_dir = "demo1_output" if "demo1" in source_name else "demo2_output" if "demo2" in source_name else f"{source_name}_output"
    cmd_build(argparse.Namespace(brief=brief, docs=docs_dir, out=output_dir,
                                 unattended=unattended, max_iters=3))


def cmd_chat(args):
    agent_path = args.agent
    docs_dir = args.docs

    with open(agent_path) as f:
        agent_def = json.load(f)

    query = input("Query: ")
    while query != "/exit":
        from forgeai.runner import run_retrieval_and_tools
        result = run_retrieval_and_tools(query, agent_def, docs_dir)
        print(f"Answer: {result['answer']}")
        print(f"Citations: {result['citations']}")
        print(f"Tools used: {result['used_tools']}")
        print(f"Confidence: {result['confidence']}")
        query = input("Query: ")


def main():
    parser = argparse.ArgumentParser(prog="forgeai")
    subparsers = parser.add_subparsers(dest="command")

    build_parser = subparsers.add_parser("build")
    build_parser.add_argument("--brief", required=True)
    build_parser.add_argument("--docs", required=True)
    build_parser.add_argument("--out", required=True)
    build_parser.add_argument("--unattended", action="store_true")
    build_parser.add_argument("--max-iters", type=int, default=3)

    chat_parser = subparsers.add_parser("chat")
    chat_parser.add_argument("--agent", required=True)
    chat_parser.add_argument("--docs", required=True)

    args = parser.parse_args()

    if args.command == "build":
        cmd_build(args)
    elif args.command == "chat":
        cmd_chat(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
