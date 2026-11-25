"""
ForgeAI - Autonomous Meta-Agent Factory
==========================================

A production-grade end-to-end autonomous meta-agent factory that turns a one-paragraph brief
and a folder of documents into a tested, declarative agent.

## Architecture

1. **Intake** - Reads brief + folder manifest, verifies groundability
2. **Generator** - Generates agent_definition.json via Prompt Tournament
3. **Eval Gen** - Auto-generates test cases from source documents
4. **Judge** - Hybrid deterministic + bias-mitigated LLM judge
5. **Optimizer** - Runs evals -> classifies failures -> surgical patches (max 3 iterations)
6. **Reporter** - Produces scorecard.json and FINAL_REPORT.md
7. **Runner** - Generic runtime for any agent_definition.json

## Demo 1: HR Policy Assistant
- Documents: 3 PDFs (shore leave, medical travel, remote work)
- Tools: current_date only
- Groundability gap: employee stock options (intentionally ungrounded)

## Demo 2: Marine Spares Assistant
- Documents: CSV (25-row inventory) + 2 PDFs (SLA terms, weather guide)
- Tools: csv_lookup, calculator, open_meteo_weather, current_date

## Quick Start

```bash
# Demo 1
python cli.py build --brief "Shore staff HR policy assistant" --docs demos/demo1_hr_policy/docs --out demo1_output --unattended

# Demo 2
python cli.py build --brief "Marine spares and port logistics assistant" --docs demos/demo2_marine_spares/docs --out demo2_output --unattended
```

## Cloud Deployment

This project can be deployed on Render or Streamlit Community Cloud using:
- `render.yaml` for Render
- `.streamlit/config.toml` for Streamlit Community Cloud

## Tests

Run the comprehensive pytest suite:
```bash
pytest tests/
```
"""