import json
import re
import textwrap
from typing import Any, Dict, List, Tuple

import polars as pl

from src.engine.constants import (
    CONTEXT_SAMPLE_ROWS,
    MAX_HISTORY_ITEMS,
    MAX_MARKDOWN_TABLE_ROWS,
)


def build_context(datasets: Dict[str, pl.DataFrame]) -> str:
    metrics_df = datasets["metrics"]
    orders_df = datasets["orders"]
    summary_df = datasets["summary"]

    metrics_schema = ", ".join(f"{name}:{dtype}" for name, dtype in metrics_df.schema.items())
    orders_schema = ", ".join(f"{name}:{dtype}" for name, dtype in orders_df.schema.items())
    summary_schema = ", ".join(f"{name}:{dtype}" for name, dtype in summary_df.schema.items())

    metrics_sample = metrics_df.head(CONTEXT_SAMPLE_ROWS).to_dicts()
    orders_sample = orders_df.head(min(5, CONTEXT_SAMPLE_ROWS)).to_dicts()
    summary_sample = summary_df.head(min(5, CONTEXT_SAMPLE_ROWS)).to_dicts()
    metrics = (
        metrics_df.get_column("METRIC").drop_nulls().unique().sort().to_list()
        if "METRIC" in metrics_df.columns
        else []
    )
    return (
        "Datasets disponibles:\n"
        f"- metrics_df schema: {metrics_schema}\n"
        f"- metrics_df filas: {metrics_df.height}\n"
        f"- orders_df schema: {orders_schema}\n"
        f"- orders_df filas: {orders_df.height}\n"
        f"- summary_df schema: {summary_schema}\n"
        f"- summary_df filas: {summary_df.height}\n"
        f"Métricas disponibles: {metrics}\n"
        f"Muestra metrics_df ({CONTEXT_SAMPLE_ROWS} filas): {metrics_sample}\n"
        f"Muestra orders_df (5 filas): {orders_sample}\n"
        f"Muestra summary_df (5 filas): {summary_sample}\n"
        "Usa SIEMPRE sintaxis de Polars. Para consultas de órdenes usa `orders_df`."
    )


def history_to_text(chat_history: List[Dict[str, str]]) -> str:
    if not chat_history:
        return "Sin historial previo."
    trimmed = chat_history[-MAX_HISTORY_ITEMS:]
    lines = []
    for msg in trimmed:
        role = msg.get("role", "user")
        content = str(msg.get("content", "")).strip()
        if content:
            lines.append(f"{role.upper()}: {content}")
    return "\n".join(lines) if lines else "Sin historial previo."


def extract_json(text: str) -> Dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))


def normalize_code(code: str) -> str:
    normalized = code.strip()
    if normalized.startswith("```"):
        normalized = normalized.strip("`")
        if normalized.lower().startswith("python"):
            normalized = normalized[6:].strip()
    normalized = normalized.replace("\\n", "\n")
    normalized = normalized.replace("\r\n", "\n")
    for i in range(9):
        normalized = normalized.replace(f"L{i}W_VALUE", f"L{i}W_ROLL")
    normalized = normalized.replace("pl.col('VALUE')", "pl.col('L0W_ROLL')")
    normalized = normalized.replace('pl.col("VALUE")', 'pl.col("L0W_ROLL")')
    normalized = normalized.replace("'VALUE'", "'L0W_ROLL'")
    normalized = normalized.replace('"VALUE"', '"L0W_ROLL"')
    normalized = normalized.replace(".sort('L0W_ROLL', reverse=True)", ".sort('L0W_ROLL', descending=True)")
    normalized = normalized.replace('.sort("L0W_ROLL", reverse=True)', '.sort("L0W_ROLL", descending=True)')
    normalized = normalized.replace("& (pl.col('WEEK') == 'L0W_ROLL')", "")
    normalized = normalized.replace('& (pl.col("WEEK") == "L0W_ROLL")', "")
    normalized = normalized.replace("'Perfect Order'", "'Perfect Orders'")
    normalized = normalized.replace('"Perfect Order"', '"Perfect Orders"')
    normalized = normalized.replace("'Mexico'", "'MX'")
    normalized = normalized.replace('"Mexico"', '"MX"')
    normalized = normalized.replace("'México'", "'MX'")
    normalized = normalized.replace('"México"', '"MX"')
    normalized = normalized.replace(".groupby(", ".group_by(")
    normalized = textwrap.dedent(normalized).strip()
    return normalized


def validate_code(code: str) -> None:
    forbidden = [
        "import ",
        "__",
        "open(",
        "exec(",
        "eval(",
        "os.",
        "sys.",
        "subprocess",
        "pathlib",
        "socket",
        "requests",
        "http",
        "pd.",
        "pandas",
    ]
    lowered = code.lower()
    for token in forbidden:
        if token in lowered:
            raise ValueError(f"Código bloqueado por seguridad: contiene `{token}`")


def to_markdown_table(df: pl.DataFrame, max_rows: int = MAX_MARKDOWN_TABLE_ROWS) -> str:
    if df.height == 0:
        return "_Sin filas para mostrar._"
    view = df.head(max_rows)
    cols = view.columns
    header = "| " + " | ".join(cols) + " |"
    sep = "| " + " | ".join(["---"] * len(cols)) + " |"
    rows = []
    for row in view.iter_rows(named=True):
        rows.append("| " + " | ".join(str(row.get(c, "")) for c in cols) + " |")
    return "\n".join([header, sep] + rows)


def execute_polars_code(datasets: Dict[str, pl.DataFrame], code: str) -> Tuple[str, str]:
    normalized = normalize_code(code)
    validate_code(normalized)
    metrics_df = datasets["metrics"]
    orders_df = datasets["orders"]
    summary_df = datasets["summary"]
    local_vars: Dict[str, Any] = {
        "pl": pl,
        "df": metrics_df.clone(),
        "metrics_df": metrics_df.clone(),
        "orders_df": orders_df.clone(),
        "summary_df": summary_df.clone(),
        "result": None,
    }
    safe_builtins = {
        "len": len,
        "min": min,
        "max": max,
        "sum": sum,
        "sorted": sorted,
        "round": round,
        "abs": abs,
        "float": float,
        "int": int,
        "str": str,
        "list": list,
        "dict": dict,
    }
    exec(normalized, {"__builtins__": safe_builtins}, local_vars)
    result = local_vars.get("result")

    if isinstance(result, pl.DataFrame):
        return ("table", to_markdown_table(result))
    if isinstance(result, pl.Series):
        return ("series", str(result.head(20).to_list()))
    if isinstance(result, (int, float, str, bool)):
        return ("scalar", str(result))
    if result is None:
        return ("text", "No se generó `result`; ajusta el código para asignarlo.")
    return ("text", str(result))
