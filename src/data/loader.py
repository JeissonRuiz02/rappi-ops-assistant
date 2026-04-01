import polars as pl


def cargar_datos_excel(path: str) -> dict[str, pl.DataFrame]:
    metrics_df = pl.read_excel(path, sheet_name="RAW_INPUT_METRICS", engine="openpyxl")
    orders_df = pl.read_excel(path, sheet_name="RAW_ORDERS", engine="openpyxl")
    summary_df = pl.read_excel(path, sheet_name="RAW_SUMMARY", engine="openpyxl")
    return {
        "metrics": metrics_df,
        "orders": orders_df,
        "summary": summary_df,
    }
