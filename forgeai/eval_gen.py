"""Grounded evaluation question generation from the active document corpus."""

import csv
import re
from pathlib import Path
from typing import Any

from forgeai.doc_loader import load_documents


def _find_refusal_topics(requirements: dict[str, Any]) -> list[str]:
    """Read unsupported topics from requirements/intake groundability data."""
    topics = requirements.get("must_refuse_topics", [])
    report = requirements.get("groundability_report", {})
    if isinstance(report, dict):
        topics = list(topics or []) + list(report.get("must_refuse_topics", []) or [])
        topics = list(topics) + list(report.get("unsupported_topics", []) or [])
    if isinstance(topics, str):
        topics = [topics]
    result: list[str] = []
    for topic in topics if isinstance(topics, list) else []:
        text = str(topic).strip()
        if text and text not in result:
            result.append(text)
    return result


def _find_supported_topics(requirements: dict[str, Any]) -> list[str]:
    report = requirements.get("groundability_report", {})
    topics = report.get("supported_topics", []) if isinstance(report, dict) else []
    if isinstance(topics, str):
        topics = [topics]
    return [str(topic).strip() for topic in topics if str(topic).strip()] if isinstance(topics, list) else []


def _csv_cases(docs_dir: str) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for path in sorted(Path(docs_dir).rglob("*.csv")):
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as stream:
                for row_number, row in enumerate(csv.DictReader(stream), start=1):
                    part = next((str(v).strip() for k, v in row.items()
                                 if k and k.strip().casefold().replace("_", " ") in {"part number", "part id", "id"}
                                 and v is not None), "")
                    if not part:
                        continue
                    quantity = next((str(v).strip() for k, v in row.items()
                                     if k and k.strip().casefold() in {"quantity", "stock", "units"} and v is not None), "")
                    location = next((str(v).strip() for k, v in row.items()
                                     if k and k.strip().casefold() in {"location", "warehouse"} and v is not None), "")
                    cases.append({
                        "id": f"csv_{path.stem}_{row_number}",
                        "question": f"In {path.name}, what quantity and location are recorded for {part}?",
                        "type": "answerable",
                        "expected_source_doc": path.name,
                        "expected_facts": [fact for fact in (part, quantity, location) if fact],
                        "expected_refusal": False,
                        "expected_tools": ["csv_lookup"],
                    })
        except (OSError, csv.Error):
            continue
    return cases


def _document_facts(docs_dir: str) -> list[tuple[str, str]]:
    facts: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for doc in load_documents(docs_dir):
        source = Path(doc.get("source", "unknown")).name
        if source.lower().endswith(".csv"):
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", str(doc.get("text", "")).strip()):
            sentence = sentence.strip()
            if len(sentence) < 12:
                continue
            item = (source, sentence)
            if item not in seen:
                seen.add(item)
                facts.append(item)
    return facts


def _answer_facts(sentence: str) -> list[str]:
    """Extract short, checkable facts from a source sentence."""
    if "penalty" in sentence.casefold() and "late delivery" in sentence.casefold():
        return ["late delivery"]
    facts = re.findall(
        r"\b\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?)?(?:-|\s+)(?:days?|months?|weeks?|years?|knots|units?|per week)\b",
        sentence, flags=re.IGNORECASE,
    )
    facts.extend(re.findall(r"\bsea\s+state\s+\d+(?:-\d+)?\b", sentence, flags=re.IGNORECASE))
    lowered = sentence.casefold()
    phrase_rules = (
        ("manager approval", "manager approval"),
        ("good standing", "good standing"),
        ("pre-approval from hr", "pre-approval from HR"),
        ("receipts", "receipts"),
        ("during storms", "during storms"),
        ("bunkering operations", "bunkering operations"),
        ("sea state", "sea state"),
        ("paid leave", "paid leave"),
    )
    for needle, fact in phrase_rules:
        if needle in lowered and fact.casefold() not in {f.casefold() for f in facts}:
            facts.append(fact)
    return facts or [sentence]


def _fact_subject(sentence: str) -> str:
    text = sentence.casefold()
    subjects = (
        ("leave", "leave eligibility"),
        ("remote", "remote-work eligibility and approval"),
        ("reimbursement", "medical travel reimbursement"),
        ("receipts", "the receipt submission deadline"),
        ("wind speed", "average wind speed"),
        ("sea state", "sea state"),
        ("bunkering", "bunkering suspension conditions"),
        ("payment terms", "supplier payment terms"),
        ("lead time", "order lead time"),
        ("penalty", "late-delivery penalty"),
    )
    for term, subject in subjects:
        if term in text:
            return subject
    words = re.findall(r"[A-Za-z0-9$-]+", sentence)
    return " ".join(words[:5]) or "the documented requirement"


def _question_for_fact(source: str, fact: str, variant: int) -> str:
    subject = _fact_subject(fact)
    templates = (
        f"What does {source} state about {subject}?",
        f"According to {source}, what is the documented requirement for {subject}?",
        f"Which value or condition does {source} give for {subject}?",
        f"Summarize {source}'s guidance on {subject}.",
        f"What should a reader know about {subject} from {source}?",
        f"What exact details does {source} record about {subject}?",
    )
    return templates[variant % len(templates)]


def _synthesize_from_docs(docs_dir: str, requirements: dict[str, Any] | None = None,
                          target: int = 22) -> list[dict[str, Any]]:
    """Build answerable, CSV, and refusal cases from real source content."""
    requirements = requirements or {}
    cases: list[dict[str, Any]] = []
    seen_questions: set[str] = set()

    def add(case: dict[str, Any]) -> None:
        key = case["question"].casefold()
        if key not in seen_questions and len(cases) < target:
            seen_questions.add(key)
            cases.append(case)

    for index, topic in enumerate(_find_refusal_topics(requirements), start=1):
        q = topic if topic.endswith(("?", ".")) else f"What does the loaded policy say about {topic}?"
        add({"id": f"refuse_{index}", "question": q, "type": "ungrounded",
             "expected_source_doc": "", "expected_facts": [], "expected_refusal": True,
             "expected_tools": []})

    document_facts = _document_facts(docs_dir)
    csv_cases = _csv_cases(docs_dir)
    for index, topic in enumerate(_find_supported_topics(requirements), start=1):
        part_match = re.search(r"\bPART[- ]\d+\b", topic, re.IGNORECASE)
        if part_match:
            part_id = part_match.group(0).replace(" ", "-").upper()
            row_case = next((case for case in csv_cases if part_id in case["expected_facts"]), None)
            if row_case:
                add({**row_case, "id": f"supported_{index}", "question": topic})
                continue
        ignored = {"what", "are", "the", "for", "and", "is", "does", "do", "from", "this", "that", "about", "rules", "guidelines", "policy", "employees", "employee"}
        words = set(re.findall(r"[a-z0-9]+", topic.casefold())) - ignored
        source_scores: dict[str, int] = {}
        for name, fact in document_facts:
            words_in_source = set(re.findall(r"[a-z0-9]+", (name + " " + fact).casefold()))
            source_scores[name] = max(source_scores.get(name, 0), len(words & words_in_source))
        source = max(source_scores, key=source_scores.get) if source_scores and max(source_scores.values()) else ""
        topic_terms = set(re.findall(r"[a-z0-9]+", topic.casefold())) - ignored
        source_facts = [fact for name, fact in document_facts if name == source]
        # Ground a requirement question only against source sentences that
        # overlap its actual subject. Including every fact from the selected
        # document made unrelated facts mandatory (for example, a late
        # delivery penalty when asking about payment terms and lead time).
        relevant_facts = [
            fact for fact in source_facts
            if topic_terms & set(re.findall(r"[a-z0-9]+", fact.casefold()))
        ]
        if relevant_facts:
            source_facts = relevant_facts
        question = topic if topic.endswith(("?", ".")) else topic + "?"
        source_expected_facts = [expected for fact in source_facts for expected in _answer_facts(fact)]
        add({"id": f"supported_{index}", "question": question,
             "type": "answerable", "expected_source_doc": source,
             "expected_facts": list(dict.fromkeys(source_expected_facts)),
             "expected_refusal": False, "expected_tools": []})

    facts = document_facts
    # Mix source-document questions with real inventory rows so every domain is tested.
    fact_index = 0
    while len(cases) < target and (facts or csv_cases):
        # Reserve a portion of the set for CSV lookup cases when a CSV is present.
        if csv_cases and (not facts or len(cases) % 3 == 2):
            case = csv_cases.pop(0) if csv_cases else None
            if case:
                add(case)
                continue
        if facts:
            source, fact = facts[fact_index % len(facts)]
            variant = (fact_index // len(facts)) % 6
            question = _question_for_fact(source, fact, variant)
            add({"id": f"doc_{fact_index + 1}", "question": question,
                 "type": "answerable", "expected_source_doc": source,
                 "expected_facts": _answer_facts(fact), "expected_refusal": False,
                 "expected_tools": []})
            fact_index += 1
        elif csv_cases:
            add(csv_cases.pop(0))
    return cases


def auto_generate_eval_dataset(docs_dir: str, enabled_tools: list[str] | None = None,
                               requirements: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return up to 22 grounded cases without synthetic placeholder questions."""
    return {"eval_dataset": _synthesize_from_docs(docs_dir, requirements, target=22)}
