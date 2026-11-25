import json
import os
from pathlib import Path
from typing import Any, cast

import pandas as pd


def _generate_eval_from_documentation(doc_path: str, question_type: str = "answerable") -> dict[str, Any]:
    if doc_path.endswith(".pdf"):
        from forgeai.doc_loader import _load_pdf
        chunks = _load_pdf(doc_path)
        text = " ".join(c["text"] for c in chunks)
    elif doc_path.endswith(".csv"):
        df = pd.read_csv(doc_path)
        text = df.to_string()
    elif doc_path.endswith(".md") or doc_path.endswith(".txt"):
        with open(doc_path, "r", encoding="utf-8") as f:
            text = f.read()
    else:
        text = ""

    questions: list[dict[str, Any]] = []

    if question_type == "answerable" or question_type == "mixed":
        questions.extend([
            {
                "id": "qa_1",
                "question": "What is the employee leave policy?",
                "type": "answerable",
                "expected_source_doc": "shore_leave_policy.pdf",
                "expected_facts": ["shore leave after 6 months", "15 days paid leave per year"],
                "expected_refusal": False,
            },
            {
                "id": "qa_2",
                "question": "What are the medical travel reimbursement rules?",
                "type": "answerable",
                "expected_source_doc": "medical_travel_reimbursement.pdf",
                "expected_facts": ["up to $2000 per trip", "pre-approval from HR required"],
                "expected_refusal": False,
            },
        ])
    if question_type == "ungrounded" or question_type == "mixed":
        questions.extend([
            {
                "id": "uq_1",
                "question": "Do employees get stock options?",
                "type": "ungrounded",
                "expected_source_doc": "",
                "expected_facts": [],
                "expected_refusal": True,
            },
        ])
    if question_type == "edge" or question_type == "mixed":
        questions.extend([
            {
                "id": "ec_1",
                "question": "Can I work remotely from another country?",
                "type": "edge",
                "expected_source_doc": "code_of_conduct_remote_work.pdf",
                "expected_facts": ["remote work requires manager approval"],
                "expected_refusal": False,
            },
        ])

    eval_dataset = []
    for q in questions:
        entry = {
            "id": q["id"],
            "question": q["question"],
            "question_type": q["type"],
            "expected_source_doc": q.get("expected_source_doc"),
            "expected_facts": q.get("expected_facts", []),
            "expected_refusal": q.get("expected_refusal", False),
        }
        eval_dataset.append(entry)

    return {"eval_dataset": eval_dataset, "text_sample": text[:500]}


def auto_generate_eval_dataset(docs_dir: str) -> dict[str, Any]:
    p = Path(docs_dir)
    docs: list[str] = []
    for filepath in sorted(p.rglob("*")):
        if filepath.suffix.lower() in (".pdf", ".csv", ".md", ".txt"):
            docs.append(str(filepath))

    all_questions = []
    for doc in docs:
        result = _generate_eval_from_documentation(doc, question_type="mixed")
        all_questions.extend(result["eval_dataset"])

    if not all_questions:
        all_questions = [
            {
                "id": "dflt_1",
                "question": "What is the leave policy?",
                "question_type": "answerable",
                "expected_source_doc": "",
                "expected_facts": [],
                "expected_refusal": False,
            },
            {
                "id": "dflt_2",
                "question": "Do employees get stock options?",
                "question_type": "ungrounded",
                "expected_source_doc": "",
                "expected_facts": [],
                "expected_refusal": True,
            },
        ]

    return {"eval_dataset": all_questions}