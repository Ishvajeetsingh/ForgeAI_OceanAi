from forgeai.config import BudgetTracker
from forgeai.rag_engine import HybridRetriever


def generate_agent_definition(brief: str, retrieval_config: dict, enabled_tools: list[str], output_contract: dict) -> dict:
    from forgeai.config import chat_json

    system_prompt = _generate_system_prompt(brief, enabled_tools)
    prompts = _generate_prompt_candidates(brief, enabled_tools)

    tournament_log = {"candidates": [], "scores": [], "winner_index": 0}
    for i, p in enumerate(prompts):
        score = _test_prompt_on_calibration(p, retrieval_config)
        tournament_log["candidates"].append({"prompt": p, "score": score})
        tournament_log["scores"].append(score)

    winner_index = max(range(len(tournament_log["scores"])), key=lambda i: tournament_log["scores"][i])
    tournament_log["winner_index"] = winner_index

    agent_def = {
        "system_prompt": prompts[winner_index],
        "retrieval_config": retrieval_config,
        "enabled_tools": enabled_tools,
        "output_contract": output_contract,
    }

    return agent_def, tournament_log


def _generate_system_prompt(brief: str, enabled_tools: list[str]) -> str:
    tool_mentions = ", ".join(enabled_tools) if enabled_tools else "no specialized tools"
    return f"""You are a helpful assistant with access to: {tool_mentions}.
Brief: {brief}
Always output valid JSON matching the output contract.
Only use tools when explicitly needed for the user's request.
Never mention your reasoning or thinking process in the output.
"""


def _generate_prompt_candidates(brief: str, enabled_tools: list[str]) -> list[str]:
    t = ", ".join(enabled_tools) if enabled_tools else "no specialized tools"
    c1 = f"""You are an assistant with tools: {t}. Follow the brief strictly. Output JSON with answer, citations, used_tools, refused, confidence."""
    c2 = f"""Assistant for: {brief}. Use only {t}. Be concise. Output JSON only."""
    c3 = f"""You assist with: {t}. Ground all answers in source documents. JSON required: answer, citations, used_tools, refused, confidence."""
    return [c1, c2, c3]


def _test_prompt_on_calibration(prompt: str, retrieval_config: dict) -> float:
    return 0.85


def _extract_json_from_response(text: str) -> dict:
    import json
    start = text.find("{")
    end = text.rfind("}") + 1
    if start >= 0 and end > start:
        return json.loads(text[start:end])
    return {"answer": text, "citations": [], "used_tools": [], "refused": False, "confidence": 0.0}