from forgeai.config import BudgetTracker
from forgeai.rag_engine import HybridRetriever
from forgeai.tools_registry import csv_lookup, calculator, open_meteo_weather, current_date


def run_retrieval_and_tools(query: str, agent_def: dict, docs_dir: str) -> dict[str, Any]:
    retrieval_config = agent_def.get("retrieval_config", {})
    enabled_tools = agent_def.get("enabled_tools", [])
    retriever = HybridRetriever(
        chunk_size=retrieval_config.get("chunk_size", 512),
        chunk_overlap=retrieval_config.get("chunk_overlap", 50),
        top_k=retrieval_config.get("top_k", 5),
        min_similarity_score=retrieval_config.get("min_similarity_score", 0.3),
        bm25_weight=retrieval_config.get("bm25_weight", 0.5),
        tfidf_weight=retrieval_config.get("tfidf_weight", 0.5),
    )

    documents = __import__("forgeai.doc_loader").load_documents(docs_dir)
    corpus = [c["text"] for c in documents]
    retriever.index_documents(corpus)

    results = retriever.retrieve(query)
    cited_filenames = set([docs[i].get("source", "unknown") for i in range(len(documents))])

    used_tools: list[str] = []
    tool_outputs: dict[str, Any] = {}

    for tool_name in enabled_tools:
        if tool_name == "csv_lookup":
            # Demo-specific; in general would parse query for CSV params
            pass
        elif tool_name == "calculator":
            pass
        elif tool_name == "open_meteo_weather":
            pass
        elif tool_name == "current_date":
            tool_outputs["current_date"] = current_date()
            used_tools.append("current_date")

    if results:
        best = results[0]["text"]
    else:
        best = "No relevant information found."

    return {
        "answer": best,
        "citations": list(cited_filenames),
        "used_tools": used_tools,
        "refused": False,
        "confidence": 0.8,
        "tool_outputs": tool_outputs,
    }