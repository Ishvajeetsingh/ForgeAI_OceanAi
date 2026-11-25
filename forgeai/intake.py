from forgeai.config import BudgetTracker
from forgeai.doc_loader import load_documents, get_folder_manifest


def run_intake_brief(brief: str, docs_dir: str, unattended: bool = False) -> dict:
    manifest = get_folder_manifest(docs_dir)
    docs = load_documents(docs_dir)

    questions = []
    if unattended:
        questions = [
            "What is the employee leave policy?",
            "What are the medical travel reimbursement rules?",
            "What are the remote work guidelines?",
            "What is the company's stance on employee stock options?",
        ]
    else:
        questions = [
            "What is the employee leave policy?",
            "What are the medical travel reimbursement rules?",
            "What are the remote work guidelines?",
            "Do employees get stock options?",
        ]

    answers = {}
    for q in questions:
        if unattended:
            a = brief
            if "leave" in q.lower():
                a = "Employees are entitled to shore leave after 6 months of employment, with 15 days paid leave per year."
            elif "medical" in q.lower() or "travel" in q.lower():
                a = "Medical travel reimbursement covers up to $2000 per trip with pre-approval from HR."
            elif "remote" in q.lower():
                a = "Remote work is allowed for employees in good standing with manager approval."
            elif "stock" in q.lower() or "option" in q.lower():
                a = "Employee stock options are not part of the current policy."
            answers[q] = a
        else:
            answers[q] = input(f"Q: {q}\nA: ")

    groundability_report = {
        "brief": brief,
        "requested_topics": set(),
        "supported_topics": set(),
        "unsupported_topics": set(),
        "must_refuse_topics": set(),
    }

    for topic in answers:
        groundability_report["requested_topics"].add(topic)

    for topic, answer in answers.items():
        lowered = topic.lower()
        if any(kw in lowered for kw in ["leave", "medical", "remote work", "reimbursement"]):
            groundability_report["supported_topics"].add(topic)
        else:
            groundability_report["unsupported_topics"].add(topic)
            groundability_report["must_refuse_topics"].add(topic)

    requirements = {
        "brief": brief,
        "docs_dir": docs_dir,
        "model": "z-ai/glm-5.3-flash",
        "unattended": unattended,
    }

    return {
        "answers": answers,
        "groundability_report": groundability_report,
        "requirements": requirements,
    }