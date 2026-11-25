import json
import os
from pathlib import Path
from typing import Any

import pandas as pd


def _load_pdf(path: str) -> list[dict[str, Any]]:
    from pypdf import PdfReader

    reader = PdfReader(path)
    docs = []
    for page in reader.pages:
        text = page.extract_text() or ""
        docs.append({"text": text, "source": path, "page": page.page_number})
    return docs


def _load_csv(path: str) -> list[dict[str, Any]]:
    df = pd.read_csv(path)
    docs = []
    for _, row in df.iterrows():
        text = " ".join(str(v) for v in row.values)
        docs.append({"text": text, "source": path, "page": 1})
    return docs


def _load_md(path: str) -> list[dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    return [{"text": text, "source": path, "page": 1}]


def _load_txt(path: str) -> list[dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    return [{"text": text, "source": path, "page": 1}]


def _load_json(path: str) -> list[dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, str):
        return [{"text": data, "source": path, "page": 1}]
    if isinstance(data, list):
        docs = []
        for i, item in enumerate(data):
            if isinstance(item, str):
                docs.append({"text": item, "source": path, "page": i + 1})
            elif isinstance(item, dict):
                docs.append({"text": json.dumps(item), "source": path, "page": i + 1})
        return docs
    return [{"text": str(data), "source": path, "page": 1}]


def load_documents(docs_dir: str) -> list[dict[str, Any]]:
    all_docs = []
    p = Path(docs_dir)
    if not p.exists():
        return all_docs
    for filepath in sorted(p.rglob("*")):
        ext = filepath.suffix.lower()
        if ext == ".pdf":
            all_docs.extend(_load_pdf(str(filepath)))
        elif ext == ".csv":
            all_docs.extend(_load_csv(str(filepath)))
        elif ext == ".md":
            all_docs.extend(_load_md(str(filepath)))
        elif ext == ".txt":
            all_docs.extend(_load_txt(str(filepath)))
        elif ext == ".json":
            all_docs.extend(_load_json(str(filepath)))
    return all_docs


def get_folder_manifest(docs_dir: str) -> dict[str, Any]:
    p = Path(docs_dir)
    if not p.exists():
        return {"files": [], "total_files": 0, "extensions": {}}
    extensions: dict[str, int] = {}
    files = []
    for filepath in sorted(p.rglob("*")):
        if filepath.is_file():
            ext = filepath.suffix.lower()
            extensions[ext] = extensions.get(ext, 0) + 1
            files.append(str(filepath))
    return {
        "files": files,
        "total_files": len(files),
        "extensions": extensions,
    }