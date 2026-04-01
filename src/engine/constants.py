MODEL_NAME = "gpt-4o"
MODEL_TEMPERATURE = 0

MAX_HISTORY_ITEMS = 6
CONTEXT_SAMPLE_ROWS = 8
MAX_MARKDOWN_TABLE_ROWS = 12

DEFAULT_ANALYSIS_BRIEF = "Consulta procesada sobre el dataset de operaciones."
DEFAULT_NEXT_STEP = (
    "Validar los hallazgos con el equipo local y definir un plan semanal con metas por zona."
)

INVALID_QUESTION_MSG = "No recibí una pregunta. Intenta con una consulta de negocio."
EXECUTION_ERROR_MSG = (
    "No pude ejecutar la consulta de forma segura.\n\n"
    "Detalle técnico: `{error_type}: {error_message}`\n\n"
    "Reformula la pregunta con mayor precisión (métrica, país/zona y periodo)."
)

REAL_DATASET_COLUMNS = (
    "COUNTRY, CITY, ZONE, ZONE_TYPE, ZONE_PRIORITIZATION, METRIC, "
    "L8W_ROLL, L7W_ROLL, L6W_ROLL, L5W_ROLL, L4W_ROLL, L3W_ROLL, "
    "L2W_ROLL, L1W_ROLL, L0W_ROLL"
)
