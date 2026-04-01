def format_agent_output(analysis: str, result_text: str, code: str, next_step: str) -> str:
    return (
        "### Análisis\n"
        f"{analysis}\n\n"
        "### Resultado\n"
        f"{result_text}\n\n"
        "### Código Polars utilizado\n"
        "```python\n"
        f"{code}\n"
        "```\n\n"
        "### Siguiente paso operacional\n"
        f"{next_step}"
    )
