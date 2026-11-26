import ast
import csv
import json
import os
import urllib.request
from datetime import datetime, timezone
from typing import Any, Optional


def csv_lookup(filename: str, query_column: str, query_value: str, return_columns: Optional[list[str]] = None) -> Any:
    filepath = os.path.abspath(filename)
    if not os.path.isfile(filepath):
        raise FileNotFoundError(f"CSV not found: {filename}")
    with open(filepath, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    matches = [r for r in rows if r.get(query_column, "").strip() == query_value.strip()]
    if not matches:
        return []
    if return_columns:
        result = []
        for m in matches:
            result.append({c: m[c] for c in return_columns if c in m})
        return result
    return matches[0]


def calculator(expression: str) -> float:
    expression = expression.strip()
    node = ast.parse(expression, mode="eval")
    _validate_ast(node)
    return eval(compile(node, "<calculator>", "eval"))


def _validate_ast(node: ast.AST) -> None:
    allowed = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow,
               ast.UAdd, ast.USub, ast.Num, ast.Constant, ast.Name)
    if type(node) not in allowed:
        raise ValueError(f"Disallowed AST node: {type(node).__name__}")
    if isinstance(node, ast.Name):
        if node.id not in ("__builtins__",):
            raise ValueError(f"Disallowed name: {node.id}")
    for child in ast.iter_child_nodes(node):
        _validate_ast(child)


def open_meteo_weather(latitude: float, longitude: float, forecast_days: int = 3) -> dict[str, Any]:
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "daily": "weathercode,temperature_2m_max,temperature_2m_min",
        "forecast_days": forecast_days,
    }
    qs = "&".join(f"{k}={v}" for k, v in params.items())
    full_url = f"{url}?{qs}"
    with urllib.request.urlopen(full_url) as resp:
        return json.loads(resp.read().decode())


def current_date() -> dict[str, str]:
    now = datetime.now(timezone.utc)
    return {
        "date": now.strftime("%Y-%m-%d"),
        "weekday": now.strftime("%A"),
        "utc_timestamp": now.isoformat(),
        "year": now.strftime("%Y"),
    }


import os
