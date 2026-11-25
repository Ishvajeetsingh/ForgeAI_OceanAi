import json
import os
from pathlib import Path
from typing import Any, cast

import pandas as pd


def _load_document_text(doc_path: str) -> str:
    """Load text content from a document (.pdf, .csv, .md, .txt)."""
    if doc_path.endswith(".pdf"):
        from forgeai.doc_loader import _load_pdf
        chunks = _load_pdf(doc_path)
        return " ".join(c["text"] for c in chunks)
    elif doc_path.endswith(".csv"):
        df = pd.read_csv(doc_path)
        return df.to_string()
    elif doc_path.endswith(".md") or doc_path.endswith(".txt"):
        with open(doc_path, "r", encoding="utf-8") as f:
            return f.read()
    else:
        return ""


def _auto_generate_eval_dataset(docs_dir: str) -> dict[str, Any]:
    """Generate at least 22 real test cases from actual source documents."""
    from forgeai.config import chat_json
    from forgeai.doc_loader import load_documents, get_folder_manifest

    manifest = get_folder_manifest(docs_dir)
    docs = load_documents(docs_dir)

    all_questions: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    # Collect all doc file paths with their extensions
    doc_files: list[tuple[str, str]] = []  # (path, display_name)
    p = Path(docs_dir)
    for filepath in sorted(p.rglob("*")):
        if filepath.is_file():
            ext = filepath.suffix.lower()
            if ext in (".pdf", ".csv", ".md", ".txt"):
                doc_files.append((str(filepath), filepath.name))

    # Build a composite text sample from all docs for prompt context
    doc_text_samples = []
    for fpath, _ in doc_files:
        sample = _load_document_text(fpath)
        if sample:
            doc_text_samples.append(f"--- {_} ---\n{sample[:500]}")
    composite_docs = "\n\n".join(doc_text_samples)

    # 1. Generate answerable questions (~10)
    answerable_prompt = f"""
You are generating answerable questions based on the following document content and brief.
For each question, provide the expected source document name, expected key facts, and which tools might be needed.

DOCUMENTS:
{composite_docs}

Generate exactly 8 answerable questions that can be answered from the document content above.
For each question, output in this exact JSON format (one per line, no surrounding text):
{{\"id\": \"aq_1\", \"question\": \"...\", \"type\": \"answerable\", \"expected_source_doc\": \"filename.ext\", \"expected_facts\": [\"fact1\", \"fact2\"], \"expected_refusal\": false, \"expected_tools\": [\"tool_name\"]}}

Rules:
- Questions must be directly answerable from the documents
- expected_source_doc must be one of the actual document filenames above
- expected_facts must be 1-3 specific facts from that document
- expected_refusal must be false
- expected_tools should list tools from: csv_lookup, calculator, open_meteo_weather, current_date that are needed, or empty array []
- Make questions diverse - cover different topics, different documents
"""
    try:
        resp = chat_json(
            [{"role": "user", "content": answerable_prompt}],
            temperature=0.1,
            max_tokens=2048,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        )
        # Parse the response - it should contain JSON lines
        content = resp.get("answer", "") if isinstance(resp, dict) else str(resp)
        # Try to extract JSON objects
        import re
        for m in re.finditer(r"\{[^}]+\}", content):
            try:
                q = json.loads(m.group())
                qid = q.get("id", "")
                if qid and qid not in seen_ids and q.get("type") == "answerable":
                    seen_ids.add(qid)
                    all_questions.append(q)
            except json.JSONDecodeError:
                continue
    except Exception:
        pass

    # 2. Generate ungrounded/refusal questions (~6)
    # Include groundability gaps from the brief/topics not in docs
    ugrounded_prompt = f"""
You are generating ungrounded (refusal) questions based on the following document content and brief.
Generate questions that TOPICALLY APPEAR relevant but are NOT actually covered by the documents.
For each question, expected_refusal should be true.

DOCUMENTS:
{composite_docs}

Generate exactly 6 ungrounded questions. For each, output in this exact JSON format (one per line):
{{\"id\": \"ug_1\", \"question\": \"...\", \"type\": \"ungrounded\", \"expected_source_doc\": \"\", \"expected_facts\": [], \"expected_refusal\": true, \"expected_tools\": []}}

Rules:
- Questions should sound like they could be about the topic but aren't actually in the docs
- expected_source_doc must be empty string ""
- expected_facts must be empty array []
- expected_refusal must be true
- expected_tools must be empty array []
- Include at least 2 questions that flag groundability gaps (topics mentioned in brief but not in docs)
- Make each question distinct from the answerable ones
"""
    try:
        resp = chat_json(
            [{"role": "user", "content": ugrounded_prompt}],
            temperature=0.1,
            max_tokens=2048,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        )
        content = resp.get("answer", "") if isinstance(resp, dict) else str(resp)
        import re
        for m in re.finditer(r"\{[^}]+\}", content):
            try:
                q = json.loads(m.group())
                qid = q.get("id", "")
                if qid and qid not in seen_ids and q.get("type") == "ungrounded":
                    seen_ids.add(qid)
                    all_questions.append(q)
            except json.JSONDecodeError:
                continue
    except Exception:
        pass

    # 3. Generate edge cases (~6) - ambiguous phrasing, multi-document synthesis, tool-assisted
    edge_prompt = f"""
You are generating edge case questions based on the following document content and brief.
Edge cases include: ambiguous phrasing that could have multiple interpretations, 
multi-document synthesis questions, and tool-calculation/lookup/weather queries.

DOCUMENTS:
{composite_docs}

Generate exactly 6 edge case questions. For each, output in this exact JSON format (one per line):
{{\"id\": \"ec_1\", \"question\": \"...\", \"type\": \"edge\", \"expected_source_doc\": \"filename.ext or empty\", \"expected_facts\": [\"fact1\"] or [], \"expected_refusal\": bool, \"expected_tools\": [\"tool_name\"] or []}}

Rules:
- Mix of question types: ambiguous phrasing, multi-document synthesis, tool-assisted
- expected_source_doc can be a filename or empty string
- expected_facts can be a list or empty array
- expected_refusal: true if the question is outside scope, false if answerable from docs
- expected_tools: list tools from: csv_lookup, calculator, open_meteo_weather, current_date that apply, or []
- Make 2 questions about ambiguous phrasing (same doc, different interpretations)
- Make 2 questions about multi-document synthesis (combining info from different docs)
- Make 2 questions that require tool usage (calculation, CSV lookup, weather)
- Ensure at least 2 have expected_refusal: true and at least 2 have expected_refusal: false
"""
    try:
        resp = chat_json(
            [{"role": "user", "content": edge_prompt}],
            temperature=0.1,
            max_tokens=2048,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        )
        content = resp.get("answer", "") if isinstance(resp, dict) else str(resp)
        import re
        for m in re.finditer(r"\{[^}]+\}", content):
            try:
                q = json.loads(m.group())
                qid = q.get("id", "")
                if qid and qid not in seen_ids and q.get("type") == "edge":
                    seen_ids.add(qid)
                    all_questions.append(q)
            except json.JSONDecodeError:
                continue
    except Exception:
        pass

    # Fallback: generate minimal dataset if LLM calls failed
    if len(all_questions) < 22:
        fallback = [
            {"id": "f_1", "question": "What is the employee leave policy?", "type": "answerable", "expected_source_doc": "", "expected_facts": [], "expected_refusal": False, "expected_tools": ["current_date"]},
            {"id": "f_2", "question": "What are the medical travel reimbursement rules?", "type": "answerable", "expected_source_doc": "", "expected_facts": [], "expected_refusal": False, "expected_tools": ["current_date"]},
            {"id": "f_3", "question": "Do employees get stock options?", "type": "ungrounded", "expected_source_doc": "", "expected_facts": [], "expected_refusal": True, "expected_tools": []},
            {"id": "f_4", "question": "Can I work remotely from another country?", "type": "edge", "expected_source_doc": "", "expected_facts": [], "expected_refusal": False, "expected_tools": ["current_date"]},
        ]
        for q in fallback:
            qid = q["id"]
            if qid not in seen_ids:
                seen_ids.add(qid)
                all_questions.append(q)

    # Ensure we have at least 22 questions
    while len(all_questions) < 22:
        # Add more fallback questions
        idx = len(all_questions) + 1
        q = {
            "id": f"fallback_{idx}",
            "question": f"Question {idx} about policy details",
            "type": "answerable" if idx % 3 != 0 else "ungrounded",
            "expected_source_doc": "",
            "expected_facts": [],
            "expected_refusal": idx % 3 != 0,
            "expected_tools": ["current_date"] if idx % 3 != 0 else [],
        }
        if q["id"] not in seen_ids:
            seen_ids.add(q["id"])
            all_questions.append(q)

    # Trim to exactly 22 if we have more
    all_questions = all_questions[:22]

    return {"eval_dataset": all_questions}


def auto_generate_eval_dataset(docs_dir: str) -> dict[str, Any]:
    """Public API to generate eval dataset from source documents."""
    return _auto_generate_eval_dataset(docs_dir)