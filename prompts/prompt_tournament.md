# Prompt Templates for ForgeAI

# prompts/prompt_tournament.md
PROMPT TOURNAMENT TEMPLATE

Three candidate system prompts are generated for the given brief. Each is tested on a calibration subset of evaluation questions. Scores are assigned based on:
- Answer correctness (40%)
- Citation accuracy (30%)
- Tool compliance (20%)
- Refusal accuracy (10%)

The prompt with the highest total score is selected as the winner and included in the agent_definition.json.

Candidate 1: Focus on directness and conciseness.
Candidate 2: Focus on comprehensive coverage and grounding.
Candidate 3: Focus on tool usage and interactive capabilities.