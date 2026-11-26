"""Intake and groundability classification from the selected document corpus."""
import re

from forgeai.config import BudgetTracker, FORGEAI_MODEL
from forgeai.doc_loader import load_documents, get_folder_manifest


def _topic_supported(question: str, documents: list[dict]) -> tuple[bool, list[str]]:
    ignored = {"what", "which", "when", "where", "how", "many", "much", "are", "is", "the", "a", "an", "and", "or", "for", "from", "does", "do", "tell", "me", "about", "please", "under", "in", "on", "to", "of", "with", "can", "will", "would", "could"}
    terms = set(re.findall(r"[a-z0-9]+", question.casefold())) - ignored
    sources = []
    for doc in documents:
        text = str(doc.get("text", ""))
        text_terms = set(re.findall(r"[a-z0-9]+", text.casefold()))
        if len(terms & text_terms) >= (1 if len(terms) <= 2 else 2):
            sources.append(str(doc.get("source", "")))
    return bool(sources), sorted(set(sources))


def run_intake_brief(brief: str, docs_dir: str, unattended: bool = False) -> dict:
    manifest = get_folder_manifest(docs_dir)
    docs = load_documents(docs_dir)
    corpus = " ".join(str(doc.get("text", "")) for doc in docs).casefold()
    is_marine_corpus = "part-" in corpus or "bunkering" in corpus or "spares" in brief.casefold()

    if is_marine_corpus:
        questions = [
            "Which warehouse holds PART-001, and what quantity is recorded?",
            "When are bunkering operations suspended, and what average wind speed is listed?",
            "What supplier payment terms and order lead times are documented?",
            "What is the employee leave policy?",
        ]
    else:
        questions = [
            "What is the employee leave policy?",
            "What are the medical travel reimbursement rules?",
            "What are the remote work guidelines?",
            "What is the employee stock option vesting schedule?",
        ]

    answers = {}
    requested_topics: set[str] = set()
    supported_topics: set[str] = set()
    unsupported_topics: set[str] = set()
    must_refuse_topics: set[str] = set()
    source_map: dict[str, list[str]] = {}

    for question in questions:
        if not unattended:
            answer = input(f"Q: {question}\nA: ")
        else:
            supported, sources = _topic_supported(question, docs)
            answer = (f"Evidence is available in {', '.join(sources)}." if supported
                      else "No supporting source was found in the loaded documents.")
        answers[question] = answer
        requested_topics.add(question)
        supported, sources = _topic_supported(question, docs)
        if supported:
            supported_topics.add(question)
            source_map[question] = sources
        else:
            unsupported_topics.add(question)
            must_refuse_topics.add(question)

    report = {
        "brief": brief,
        "requested_topics": requested_topics,
        "supported_topics": supported_topics,
        "unsupported_topics": unsupported_topics,
        "must_refuse_topics": must_refuse_topics,
        "supporting_sources": source_map,
        "manifest": manifest,
    }
    requirements = {
        "brief": brief,
        "docs_dir": docs_dir,
        "model": FORGEAI_MODEL,
        "unattended": unattended,
    }
    return {"answers": answers, "groundability_report": report, "requirements": requirements}
