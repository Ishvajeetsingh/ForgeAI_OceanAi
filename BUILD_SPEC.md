# ForgeAI — Complete Autonomous Build Specification (OceanAI Assignment)

Build a production-grade, end-to-end autonomous meta-agent factory (**ForgeAI**) in Python 3.11+ that turns a one-paragraph brief + a folder of documents into a tested, declarative agent (`agent_definition.json`), optimizes it via a critic-optimizer loop (max 3 iterations), and outputs an honest evaluation report.

## Architecture & Required Files

1. `requirements.txt`
   `openai>=1.40.0`, `pydantic>=2.7.0`, `python-dotenv>=1.0.1`, `pypdf>=4.2.0`, `fpdf2>=2.7.9`, `pandas>=2.2.0`, `numpy>=1.26.0`, `scikit-learn>=1.5.0`, `rank-bm25>=0.2.2`, `requests>=2.32.0`, `streamlit>=1.37.0`, `rich>=13.7.0`, `pytest>=8.2.0`

2. `forgeai/config.py`
   - OpenAI-compatible client for NVIDIA NIM (`NVIDIA_BASE_URL`, `NVIDIA_API_KEY`) using `FORGEAI_MODEL` (`z-ai/glm-5.3-flash`) with automatic retry + fallback to `FORGEAI_FALLBACK_MODEL` (`nvidia/nemotron-3.5-lightning-30b-a3b`).
   - `BudgetTracker` tracking `prompt_tokens`, `completion_tokens`, `total_tokens`, `latency_sec`, and `llm_calls`, with `check_budget(max_tokens, max_seconds)` for early stopping.
   - `chat_json(messages, schema_hint, temperature=0.1)` with robust JSON extraction/repair.

3. `forgeai/doc_loader.py`
   - Loads `.pdf` (per-page via `pypdf`), `.csv` (schema + rows via `pandas`), `.md`, `.txt`, and `.json`.
   - Provides `load_documents(docs_dir)` and `get_folder_manifest(docs_dir)`.

4. `forgeai/tools_registry.py`
   - Exact 4 tools with OpenAI tool schemas + safe execution:
     1. `csv_lookup(filename, query_column, query_value, return_columns=None)`
     2. `calculator(expression)` — safe AST math evaluator (no `eval()`).
     3. `open_meteo_weather(latitude, longitude, forecast_days=3)` — keyless `https://api.open-meteo.com/v1/forecast` call.
     4. `current_date()` — returns current ISO date, weekday, UTC timestamp, and year.

5. `forgeai/rag_engine.py`
   - Configurable chunker (`chunk_size`, `chunk_overlap`) + Hybrid Retriever combining BM25 (`rank_bm25`) and TF-IDF cosine similarity (`scikit-learn`) with configurable weights and `min_similarity_score` threshold.

6. `forgeai/intake.py` (Core Req 1 & 2)
   - **Intake Interviewer**: Reads brief + folder manifest; supports both interactive CLI Q&A (max 5 questions) and `--unattended` mode (auto-answers from brief + docs without blocking on `input()`).
   - **Groundability Guard**: Verifies every topic/capability requested in the brief against actual document contents BEFORE agent generation. Flags unsupported topics in `groundability_report` and automatically adds them to `must_refuse_topics` so the agent refuses rather than hallucinates.
   - Saves `requirements.json`.

7. `forgeai/generator.py` (Core Req 3 + Stretch Goal: Prompt Tournament)
   - Generates declarative `agent_definition.json`:
     - `system_prompt` selected via **Prompt Tournament** (generates 3 distinct candidate prompts, tests them on a calibration subset, logs scores in `prompt_tournament.json`, picks winner).
     - `retrieval_config` (`chunk_size`, `chunk_overlap`, `top_k`, `min_similarity_score`, `bm25_weight`, `tfidf_weight`).
     - `enabled_tools` — strictly attaches ONLY tools required by the brief (e.g., HR policy agent gets `["current_date"]` only; never attaches weather/CSV tools unless needed).
     - `output_contract` — JSON schema requiring `answer`, `citations`, `used_tools`, `refused`, `confidence`.

8. `forgeai/eval_gen.py` (Core Req 4)
   - Auto-generates >= 22 test cases (`eval_dataset.json`) directly from the source documents using committed prompt templates in `prompts/eval_generation.md`:
     - ~10 answerable questions (with `expected_source_doc` + `expected_facts`)
     - ~6 out-of-scope / ungrounded questions (`expected_refusal: true`, including flagged groundability gaps)
     - ~6 edge cases (ambiguous phrasing, multi-document synthesis, tool-assisted queries).

9. `forgeai/judge.py` (Core Req 5)
   - Hybrid deterministic + bias-mitigated LLM judge:
     - Deterministic checks: JSON output contract validity, source filename citation match, refusal accuracy, tool selection compliance.
     - Anti-bias LLM rubric: decomposed binary yes/no checks on anonymized responses (no iteration/prompt metadata shown to prevent self-preference, fixed binary criteria to prevent verbosity bias, independent per-fact scoring to prevent position bias).

10. `forgeai/optimizer.py` (Core Req 6 + Stretch Goal: Budget Enforcement)
    - Runs evals -> classifies every failure into `retrieval_miss`, `prompt_defect`, `hallucination`, or `wrong_refusal`.
    - Applies targeted surgical patches (never full regeneration!) for up to **3 iterations**:
      - `retrieval_miss` -> adjusts `top_k`, `chunk_size`/`chunk_overlap`, or lowers `min_similarity_score`.
      - `prompt_defect` -> appends targeted rule to `system_prompt`.
      - `hallucination` -> tightens grounding constraint + raises `min_similarity_score` + expands `must_refuse_topics`.
      - `wrong_refusal` -> relaxes `min_similarity_score` and clarifies in-scope boundaries.
    - Enforces token/latency budget early stopping. Logs every iteration in `iteration_logs.json`.

11. `forgeai/reporter.py` (Core Req 7)
    - Produces `scorecard.json` and `FINAL_REPORT.md` with per-iteration scorecard table, patch history, Prompt Tournament comparison, and an **Honest Failure Analysis** section detailing any remaining failing cases and root causes (never fabricating 100%).

12. `forgeai/runner.py` (Core Req 8)
    - Generic runtime loading any `agent_definition.json` + `docs_dir`, running retrieval + multi-turn tool calls + JSON output contract enforcement.

13. `cli.py` & `app.py` (Core Req 8 + Stretch Goals: UI, Human Checkpoint, Hosting)
    - `cli.py`: `build` command (`--brief`, `--docs`, `--out`, `--unattended`, `--max-iters 3`) and `chat` command (`--agent`, `--docs`).
    - `app.py`: Streamlit web UI with 3 tabs: (1) Agent Factory with optional Human Checkpoint to edit `requirements.json`, (2) Live Agent Chat Runner loading any `agent_definition.json`, (3) Evaluation Scorecard & Honest Failure Report viewer.
    - Include `render.yaml` and `.streamlit/config.toml` for one-click cloud hosting on Render or Streamlit Community Cloud.

14. Two Full End-to-End Demonstrations (Core Req 9)
    - Commit committed synthesis/meta prompts in `prompts/`.
    - **Demo 1 (`demos/demo1_hr_policy/`)**: Shore Staff HR Policy Assistant over 3 realistic PDF documents (`shore_leave_policy.pdf`, `medical_travel_reimbursement.pdf`, `code_of_conduct_remote_work.pdf` generated via `fpdf2`). Brief intentionally asks for leave, medical claims, remote work rules, AND employee stock options (ungrounded gap so Groundability Guard flags it!). Must select ONLY `["current_date"]`. Run `cli.py build --unattended` to generate and commit all real artifacts (`requirements.json`, `prompt_tournament.json`, `agent_definition.json`, `eval_dataset.json`, `iteration_logs.json`, `scorecard.json`, `FINAL_REPORT.md`).
    - **Demo 2 (`demos/demo2_marine_spares/`)**: Vessel Spare Parts & Port Logistics Assistant over a 25-row `spares_inventory.csv` + 2 PDFs (`supplier_sla_terms.pdf`, `port_weather_bunkering_guide.pdf`). Uses `["csv_lookup", "calculator", "open_meteo_weather", "current_date"]`. Run `cli.py build --unattended` to generate and commit all real artifacts.

15. `tests/` & `README.md`
    - Comprehensive `pytest` suite covering tools, doc loader, groundability guard, retriever, runner, and CLI.
    - Detailed `README.md` with architecture diagram, setup, unattended CLI instructions for OceanAI reviewers, cloud deployment guide, and summary of Demo 1 & Demo 2 results.

## Critical NVIDIA NIM Client Safeguard (orgeai/config.py)
- Always pass extra_body={"chat_template_kwargs": {"enable_thinking": False}} and max_tokens=2048 on OpenAI-compatible NIM chat completion calls so reasoning models return direct message.content quickly without exhausting tokens on thinking traces.
- Always extract response text safely via (msg.content or getattr(msg, "reasoning_content", None) or "").strip() so NoneType errors can never occur.
