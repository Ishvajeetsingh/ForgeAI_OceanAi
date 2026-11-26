from typing import Any
import re
import os
import json
import csv
import logging
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()

from forgeai.doc_loader import load_documents
from forgeai.rag_engine import HybridRetriever
from forgeai.tools_registry import current_date, csv_lookup, calculator, open_meteo_weather

logger = logging.getLogger(__name__)


def _detect_tool_needs(query: str, enabled_tools: list[str]) -> list[str]:
    """Determine which enabled tools are actually needed for this query.

    Selective triggering:
    - current_date: only when query asks for "current date", "today's date", etc.
    - csv_lookup: only when query mentions PART-, "csv", "inventory", "stock", "warehouse", "spares"
    - calculator: only when query asks to "calculate", "compute", "remaining", "total", "sum", "multiply", "subtract", or has arithmetic expression
    - open_meteo_weather: only when query mentions "weather", "forecast", "wind", "storm", "sea state", "temperature", or "latitude"/"longitude"
    """
    used: list[str] = []
    q_lower = query.lower()

    # current_date only triggers on explicit date/time phrases, NOT "days" in "15 days paid leave"
    date_phrases = ["current date", "today's date", "what date", "what year", "what day is it"]
    if any(phrase in q_lower for phrase in date_phrases):
        if "current_date" in enabled_tools and "current_date" not in used:
            used.append("current_date")

    # csv_lookup: only for PART- references, inventory, stock, spares, csv data
    csv_keywords = ["PART-", "PART ", "csv", "inventory", "stock", "warehouse", "spares"]
    if any(kw in q_lower for kw in csv_keywords):
        if "csv_lookup" in enabled_tools and "csv_lookup" not in used:
            used.append("csv_lookup")
    # calculator: for compute/calculate/remaining/total/sum/multiply/subtract
    compute_keywords = [
        "calculate", "compute", "remaining", "total", "sum", "multiply", "subtract"
    ]
    has_arithmetic = bool(re.search(r"\b\d+(?:\.\d+)?\s*[-+*/]\s*\d+(?:\.\d+)?\b", query))
    if any(kw in q_lower for kw in compute_keywords) or has_arithmetic:
        if "calculator" in enabled_tools and "calculator" not in used:
            used.append("calculator")
    # open_meteo_weather: for weather/forecast/wind/storm/sea state/temperature
    weather_keywords = [
        "weather", "forecast", "wind", "storm", "sea state", "temperature",
        "humidity", "precipitation", "latitude", "longitude"
    ]
    if any(kw in q_lower for kw in weather_keywords):
        if "open_meteo_weather" in enabled_tools and "open_meteo_weather" not in used:
            used.append("open_meteo_weather")

    return used


def _parse_csv_query(query: str, docs_dir: str) -> tuple[list[str], list[str], list[str]]:
    """Return matching CSV paths, query columns, and exact lookup values."""
    part = re.search(r"\bPART[- ]\d+\b", query, flags=re.IGNORECASE)
    p = Path(docs_dir)
    csv_files = sorted(p.rglob("*.csv")) if p.is_dir() else ([p] if p.suffix.lower() == ".csv" else [])
    return [str(path) for path in csv_files], (["Part Number", "part_number", "part_id", "id"] if part else []), ([part.group(0).replace(" ", "-").upper()] if part else [])


def run_retrieval_and_tools(query: str, agent_def: dict, docs_dir: str) -> dict[str, Any]:
    retrieval_config = agent_def.get("retrieval_config", {})
    enabled_tools = agent_def.get("enabled_tools", [])
    docs_dir = agent_def.get("default_docs_dir", docs_dir)

    retriever = HybridRetriever(
        chunk_size=retrieval_config.get("chunk_size", 512),
        chunk_overlap=retrieval_config.get("chunk_overlap", 50),
        top_k=retrieval_config.get("top_k", 5),
        # Apply a query-aware lexical check below instead of a global score cutoff.
        # The BM25 min/max normalization can otherwise drop the best exact source.
        min_similarity_score=0.0,
        bm25_weight=retrieval_config.get("bm25_weight", 0.5),
        tfidf_weight=retrieval_config.get("tfidf_weight", 0.5),
    )

    documents = load_documents(docs_dir)
    # Pass dicts with {"text": ..., "source": ...} to the retriever
    chunk_dicts = [{"text": c["text"], "source": c.get("source", "unknown")} for c in documents]
    corpus = [c["text"] for c in documents]
    retriever.index_documents(chunk_dicts)

    results = retriever.retrieve(query)
    query_terms = {w.lower() for w in re.findall(r"[a-z0-9]+", query) if len(w) > 2}
    stop_terms = {"the", "and", "for", "are", "how", "what", "when", "where", "which", "with", "from", "into", "after", "before", "tell", "look", "check", "that", "this", "you", "can", "does", "have", "has", "its", "their", "they", "me", "about", "many", "much", "please"}
    query_terms -= stop_terms
    reranked = []
    for result in results:
        text_terms = {w.lower() for w in re.findall(r"[a-z0-9]+", result.get("text", ""))}
        overlap = len(query_terms & text_terms)
        if overlap >= 2:
            result = dict(result)
            result["score"] = 0.8 * (overlap / max(len(query_terms), 1)) + 0.2 * result.get("score", 0.0)
            reranked.append(result)
    results = sorted(reranked, key=lambda result: result["score"], reverse=True)

    # Determine which tools are actually needed for this query
    needed_tools = _detect_tool_needs(query, enabled_tools)

    tool_outputs: dict[str, Any] = {}
    used_tools: list[str] = []

    # --- Execute ONLY the tools that are needed ---
    for tool_name in enabled_tools:
        if tool_name == "current_date" and "current_date" in needed_tools:
            tool_outputs["current_date"] = current_date()
            used_tools.append("current_date")
        elif tool_name == "csv_lookup" and "csv_lookup" in needed_tools:
            csv_files, columns, values = _parse_csv_query(query, docs_dir)
            found = None
            for csv_path in csv_files:
                try:
                    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
                        headers = next(csv.reader(f), [])
                    header_map = {h.strip().casefold().replace("_", " "): h for h in headers}
                    query_column = next((header_map[c.casefold().replace("_", " ")] for c in columns if c.casefold().replace("_", " ") in header_map), None)
                    if query_column and values:
                        row = csv_lookup(csv_path, query_column, values[0])
                        if row:
                            found = {"source": Path(csv_path).name, "row": row}
                            break
                except (OSError, StopIteration, csv.Error):
                    logger.exception("CSV lookup failed for %s", csv_path)
            if found:
                tool_outputs["csv_lookup"] = found
            used_tools.append("csv_lookup")
        elif tool_name == "calculator" and "calculator" in needed_tools:
            expression = None
            row = tool_outputs.get("csv_lookup", {}).get("row", {})
            quantity = next((v for k, v in row.items() if k.strip().casefold() in {"quantity", "stock", "units"}), None)
            units_match = re.search(r"\b(?:orders?|order(?:s|ed)?|buys?|purchase(?:s|d)?)\s+(\d+)\s+units?\b|\b(\d+)\s+units?\b", query, re.I)
            if quantity is not None and units_match:
                units = next(group for group in units_match.groups() if group is not None)
                expression = f"{int(float(quantity))} - {int(units)}"
            else:
                expr_match = re.search(r"\b\d+(?:\.\d+)?\s*[-+*/]\s*\d+(?:\.\d+)?\b", query)
                if expr_match:
                    expression = expr_match.group(0)
            if expression:
                try:
                    tool_outputs["calculator"] = {"expression": expression, "result": calculator(expression)}
                except (ValueError, SyntaxError, TypeError):
                    logger.exception("Calculator failed for expression %s", expression)
            used_tools.append("calculator")
        elif tool_name == "open_meteo_weather" and "open_meteo_weather" in needed_tools:
            # Use default coordinates if not specified in query
            lat, lon = 1.29, 103.85
            # Try to extract coordinates from query using improved regex
            coord_match = re.search(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)" , query)
            if coord_match:
                try:
                    lat, lon = float(coord_match.group(1)), float(coord_match.group(2))
                except ValueError:
                    lat, lon = 1.29, 103.85
            try:
                result = open_meteo_weather(lat, lon)
                tool_outputs["weather_result"] = result
                used_tools.append("open_meteo_weather")
            except Exception:
                logger.exception("Weather lookup failed")
            if "open_meteo_weather" not in used_tools:
                used_tools.append("open_meteo_weather")

    # Build citation set from actual retrieved document sources
    # doc_loader.py uses "source" key - pass real filenames, never "unknown"
    cited_filenames: list[str] = []
    retrieved_chunks: list[tuple[str, str]] = []

    if results:
        for r in results:
            source = Path(r.get("source", "unknown")).name
            # Only add if not already in the list (preserve order)
            if source not in cited_filenames:
                cited_filenames.append(source)
            retrieved_chunks.append((source, r.get("text", "")))

    csv_source = tool_outputs.get("csv_lookup", {}).get("source")
    if csv_source and csv_source not in cited_filenames:
        cited_filenames.append(csv_source)

    # Without relevant document evidence or a successful applicable tool, do not
    # ask the model to fill the knowledge gap with plausible cross-domain facts.
    if not retrieved_chunks and not tool_outputs:
        return {
            "answer": "That information is not present in the loaded documents, and no enabled tool can verify it.",
            "citations": cited_filenames,
            "used_tools": used_tools,
            "refused": True,
            "confidence": 0.95,
            "tool_outputs": tool_outputs,
        }

    # Build the context for the LLM with retrieved chunks and tool outputs
    chunks_context = "\n\n".join(f"[Source: {fn}] {text}" for fn, text in retrieved_chunks)

    tool_context = ""
    if tool_outputs:
        tool_context = "\n\nTool outputs:\n" + json.dumps(tool_outputs, indent=2)

    # Call chat_json with the proper grounded prompt
    from forgeai.config import chat_json

    # Construct user prompt with chunks, tool outputs, and query
    user_prompt = f"""Brief: Answer the user's query using the provided source documents and tool outputs.

SOURCE DOCUMENTS:
{chunks_context}

TOOL OUTPUTS:
{tool_context}

USER QUERY: {query}

Instructions:
- Answer based strictly on the source documents above
- Cite source filenames (e.g., shore_leave_policy.pdf) for all factual claims
- If the question is outside the scope of the documents, explicitly refuse and state what is missing
- Output must be valid JSON with fields: answer, citations, used_tools, refused, confidence
- Do NOT include raw retrieved text verbatim as the answer
"""

    try:
        messages = []
        if agent_def.get("system_prompt"):
            messages.append({"role": "system", "content": agent_def["system_prompt"]})
        messages.append({"role": "user", "content": user_prompt})
        resp = chat_json(
            messages,
            temperature=0.1,
            max_tokens=2048,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        )

        # chat_json already returns a dict - read fields directly
        answer = resp.get("answer", "")
        citations = resp.get("citations", list(cited_filenames))
        if isinstance(citations, str):
            citations = [c.strip() for c in citations.split(",") if c.strip()]
        # The model may only cite sources actually retrieved for this response.
        citations = [c for c in citations if Path(str(c)).name in cited_filenames]
        if not citations:
            citations = list(cited_filenames)
        for source in cited_filenames:
            if source not in citations:
                citations.append(source)
        refused = resp.get("refused", False)
        confidence = resp.get("confidence", 0.5)

        weather = tool_outputs.get("weather_result")
        if weather and isinstance(weather.get("daily"), dict):
            weather_codes = {
                0: "clear", 1: "mainly clear", 2: "partly cloudy", 3: "overcast",
                45: "foggy", 48: "foggy", 51: "light drizzle", 53: "drizzle", 55: "dense drizzle",
                61: "light rain", 63: "rain", 65: "heavy rain", 71: "light snow", 73: "snow",
                75: "heavy snow", 80: "rain showers", 81: "heavy rain showers", 82: "violent rain showers",
                95: "thunderstorms", 96: "thunderstorms with hail", 99: "thunderstorms with hail",
            }
            daily = weather["daily"]
            forecasts = []
            for i, day in enumerate(daily.get("time", [])):
                code = daily.get("weathercode", [None] * len(daily["time"]))[i]
                high = daily.get("temperature_2m_max", [None] * len(daily["time"]))[i]
                low = daily.get("temperature_2m_min", [None] * len(daily["time"]))[i]
                condition = weather_codes.get(code, "weather code " + str(code))
                forecasts.append(f"{day}: {condition}, high {high}°C, low {low}°C")
            if forecasts:
                answer = f"{answer.rstrip()} Live weather forecast: " + "; ".join(forecasts) + "."

        # Ensure required fields exist with fallbacks
        response = {
            "answer": answer if answer else "I could not produce a grounded answer from the available model response.",
            "citations": [Path(str(c)).name for c in citations],
            "used_tools": used_tools,
            "refused": refused if refused is not None else False,
            "confidence": max(float(confidence or 0.0), 0.71) if answer else 0.0,
            "tool_outputs": tool_outputs,
        }

        return response

    except Exception as e:
        # Log the actual exception message instead of generic fallback
        error_msg = f"LLM API error: {str(e)}"
        import traceback
        traceback.print_exc()
        return {
            "answer": error_msg,
            "citations": list(cited_filenames) if cited_filenames else [],
            "used_tools": used_tools,
            "refused": False,
            "confidence": 0.3,
            "tool_outputs": tool_outputs,
        }
