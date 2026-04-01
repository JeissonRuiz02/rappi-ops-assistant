from typing import Dict, Tuple

import polars as pl


def _pct(v: float) -> str:
    return f"{v:.1%}"


def _safe_float(value) -> float:
    try:
        return float(value)
    except Exception:
        return 0.0


def confidence_score(result_df: pl.DataFrame, intent: str) -> Tuple[str, str]:
    if result_df.height == 0:
        return ("Baja", "No hay filas en el resultado.")

    null_ratio = result_df.null_count().to_numpy().sum() / max(result_df.height * max(result_df.width, 1), 1)
    coverage = 1 - null_ratio

    if intent == "orders_growth_5w" and "L5W" in result_df.columns:
        small_base_ratio = (
            result_df.select((pl.col("L5W") < 10).mean()).item(0, 0)
            if result_df.height > 0
            else 0.0
        )
        if small_base_ratio > 0.4:
            return ("Media", "Varias zonas tienen base chica de órdenes, el crecimiento puede estar inflado.")
        if "Perfect Orders" in result_df.columns:
            quality_nulls = result_df.select(pl.col("Perfect Orders").is_null().mean()).item(0, 0)
            if quality_nulls > 0.4:
                return ("Media", "Falta cobertura suficiente de métricas de calidad para explicar crecimiento.")

    if coverage >= 0.9:
        return ("Alta", "Cobertura de datos alta y resultado consistente.")
    if coverage >= 0.75:
        return ("Media", "Cobertura aceptable con algunos nulos.")
    return ("Baja", "Cobertura limitada por valores nulos.")


def summarize_intent(intent: str, result_df: pl.DataFrame) -> Dict[str, str]:
    if result_df.height == 0:
        return {
            "what_happened": "No se encontraron registros para esta consulta.",
            "why_it_matters": "Sin datos suficientes no es posible priorizar acciones confiables.",
            "risk_note": "Revisar filtros de país, zona y nombre de métrica.",
        }

    if intent == "top_lead_penetration":
        top = result_df.row(0, named=True)
        fifth = result_df.row(min(result_df.height - 1, 4), named=True)
        spread = _safe_float(top["L0W_ROLL"]) - _safe_float(fifth["L0W_ROLL"])
        return {
            "what_happened": (
                f"La zona líder es {top['ZONE']} con Lead Penetration de {top['L0W_ROLL']:.2f}; "
                f"la brecha contra la quinta zona es {spread:.2f}."
            ),
            "why_it_matters": "La concentración sugiere playbooks comerciales muy efectivos en zonas puntuales.",
            "risk_note": "Validar si hay efectos de estacionalidad o campañas temporales.",
        }

    if intent == "perfect_orders_by_zone_type":
        rows = {r["ZONE_TYPE"]: _safe_float(r["avg_perfect_orders"]) for r in result_df.iter_rows(named=True)}
        wealthy = rows.get("Wealthy", 0.0)
        non_wealthy = rows.get("Non Wealthy", 0.0)
        diff = wealthy - non_wealthy
        return {
            "what_happened": f"Diferencia de Perfect Orders entre segmentos: {diff:.3f} puntos absolutos.",
            "why_it_matters": "La brecha indica potencial de estandarizar calidad operativa entre segmentos.",
            "risk_note": "Comparar también por ciudad para no ocultar variabilidad local.",
        }

    if intent == "avg_lead_by_country":
        top = result_df.row(0, named=True)
        bottom = result_df.row(result_df.height - 1, named=True)
        return {
            "what_happened": (
                f"Mayor promedio: {top['COUNTRY']} ({top['avg_lead_penetration']:.3f}); "
                f"menor promedio: {bottom['COUNTRY']} ({bottom['avg_lead_penetration']:.3f})."
            ),
            "why_it_matters": "Permite priorizar países rezagados para coaching comercial y expansión de leads.",
            "risk_note": "Normalizar por tamaño de mercado para comparaciones estratégicas.",
        }

    if intent == "high_lead_low_perfect":
        return {
            "what_happened": (
                f"Se detectaron {result_df.height} zonas con alto Lead Penetration y bajo Perfect Orders."
            ),
            "why_it_matters": "Existe demanda, pero se pierde valor por fricción en calidad/experiencia.",
            "risk_note": "Cruzar con defect rate y tiempos de entrega para detectar la causa raíz.",
        }

    if intent == "trend_8w":
        start = _safe_float(result_df.filter(pl.col("WEEK") == "L8W_ROLL").select("VALUE").item(0, 0))
        end = _safe_float(result_df.filter(pl.col("WEEK") == "L0W_ROLL").select("VALUE").item(0, 0))
        delta = end - start
        return {
            "what_happened": f"Cambio acumulado de 8 semanas: {delta:.3f} ({_pct(delta / start) if start else 'N/A'}).",
            "why_it_matters": "La pendiente temporal ayuda a decidir si intervenir o escalar una práctica.",
            "risk_note": "Revisar volatilidad intermedia, no solo punto inicial vs final.",
        }

    if intent == "orders_growth_5w":
        top = result_df.row(0, named=True)
        median_growth = result_df.select(pl.col("growth_5w").median()).item(0, 0)
        quality_note = ""
        if "Perfect Orders" in result_df.columns:
            po_valid = result_df.filter(pl.col("Perfect Orders").is_not_null())
            if po_valid.height > 0:
                po_median = po_valid.select(pl.col("Perfect Orders").median()).item(0, 0)
                quality_note = f" Perfect Orders mediano en estas zonas: {po_median:.3f}."
        profitability_note = ""
        if "Gross Profit UE" in result_df.columns:
            gp_valid = result_df.filter(pl.col("Gross Profit UE").is_not_null())
            if gp_valid.height > 0:
                gp_median = gp_valid.select(pl.col("Gross Profit UE").median()).item(0, 0)
                profitability_note = f" Gross Profit UE mediano: {gp_median:.3f}."
        return {
            "what_happened": (
                f"Zona top: {top['ZONE']} con crecimiento de órdenes {_pct(_safe_float(top['growth_5w']))} "
                f"(L5W={top['L5W']}, L0W={top['L0W']})."
            ),
            "why_it_matters": (
                f"El crecimiento mediano del top analizado es {_pct(_safe_float(median_growth))}; "
                f"hay señales de expansión acelerada.{quality_note}{profitability_note}"
            ),
            "risk_note": "Vigilar bases pequeñas (L5W bajo) para evitar sobreinterpretar crecimientos extremos.",
        }

    return {
        "what_happened": "Consulta procesada correctamente.",
        "why_it_matters": "El resultado aporta señal útil para priorizar acciones.",
        "risk_note": "Validar con owner local antes de escalar decisiones.",
    }
