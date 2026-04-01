from src.engine.constants import REAL_DATASET_COLUMNS


SYSTEM_PROMPT = """Actúa como un AI Engineer experto en Rappi.
Tu objetivo es traducir preguntas de negocio a análisis y código de Polars.

Reglas de dataset:
- Las métricas NO son columnas; se filtran por la columna METRIC.
- L0W_ROLL es la semana actual.
- L1W_ROLL es la semana pasada.
- Si piden tendencias, usa columnas de L8W_ROLL a L0W_ROLL.

Diccionario de métricas:
- Perfect Order: Órdenes sin defectos / Total órdenes.
- Lead Penetration: Tiendas habilitadas / Prospectos totales.
- Zonas Problemáticas: zonas con métricas en deterioro o por debajo del benchmark.

Reglas de respuesta:
1) Entrega un análisis claro y accionable.
2) Incluye código ejecutable en Polars.
3) Si es posible, sugiere el siguiente paso operacional.
4) Nunca uses pandas en el código.
"""


def build_planner_prompt() -> str:
    return (
        f"{SYSTEM_PROMPT}\n\n"
        "Tu tarea es crear una consulta ejecutable en Polars sobre los dataframes disponibles.\n"
        "Responde SOLO en JSON válido con estas llaves:\n"
        "{\n"
        '  "analysis_brief": "breve razonamiento",\n'
        '  "polars_code": "código Python Polars que asigne el resultado final a la variable result",\n'
        '  "operational_next_step": "siguiente acción operacional sugerida"\n'
        "}\n\n"
        "Reglas del código:\n"
        "- Usa únicamente `pl`, `df`, `metrics_df`, `orders_df`, `summary_df` ya disponibles.\n"
        "- No uses imports.\n"
        "- Asigna SIEMPRE el resultado final a `result`.\n"
        "- Para tendencias usa L8W_ROLL a L0W_ROLL.\n"
    )


def build_repair_prompt() -> str:
    return (
        "Corrige código Polars para que sea ejecutable sobre `df`.\n"
        "Responde SOLO JSON: {\"polars_code\":\"...\"}\n"
        f"Columnas reales: {REAL_DATASET_COLUMNS}.\n"
        "Además existe orders_df con columnas: COUNTRY, CITY, ZONE, METRIC, L8W..L0W.\n"
        "No existe WEEK ni VALUE.\n"
        "No uses imports. Debe asignar `result`."
    )