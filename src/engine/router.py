import re
import polars as pl
from typing import Optional, Dict, Any
import unicodedata

from src.engine.insights import confidence_score, summarize_intent


COUNTRY_ALIASES = {
    "mexico": "MX",
    "méxico": "MX",
    "mx": "MX",
    "colombia": "CO",
    "co": "CO",
    "ecuador": "EC",
    "ec": "EC",
    "peru": "PE",
    "perú": "PE",
    "pe": "PE",
    "brasil": "BR",
    "brazil": "BR",
    "br": "BR",
    "argentina": "AR",
    "ar": "AR",
    "chile": "CL",
    "cl": "CL",
    "costa rica": "CR",
    "cr": "CR",
    "uruguay": "UY",
    "uy": "UY",
}


def _normalize_text(text: str) -> str:
    lowered = text.lower().strip()
    ascii_text = "".join(
        ch for ch in unicodedata.normalize("NFD", lowered) if unicodedata.category(ch) != "Mn"
    )
    return re.sub(r"\s+", " ", ascii_text).strip()


def _has_any(text: str, keywords: list[str]) -> bool:
    return any(k in text for k in keywords)


def _to_markdown(df: pl.DataFrame, max_rows: int = 15) -> str:
    if df.height == 0:
        return "_Sin filas para mostrar._"
    view = df.head(max_rows)
    cols = view.columns
    lines = [
        "| " + " | ".join(cols) + " |",
        "| " + " | ".join(["---"] * len(cols)) + " |",
    ]
    for row in view.iter_rows(named=True):
        lines.append("| " + " | ".join(str(row[c]) for c in cols) + " |")
    return "\n".join(lines)


def _as_records(df: pl.DataFrame, max_rows: int = 30) -> list[dict]:
    return df.head(max_rows).to_dicts()


def _extract_country_code(question: str) -> Optional[str]:
    q = _normalize_text(question)
    for alias, code in COUNTRY_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", q):
            return code
    return None


def _extract_zone(question: str, metrics_df: pl.DataFrame, orders_df: pl.DataFrame) -> Optional[str]:
    q = _normalize_text(question)
    zones = set(metrics_df.get_column("ZONE").drop_nulls().to_list()) | set(
        orders_df.get_column("ZONE").drop_nulls().to_list()
    )
    for zone in zones:
        if zone and zone.lower() in q:
            return zone
    return None


def _extract_metric(question: str, metrics_df: pl.DataFrame) -> Optional[str]:
    q = _normalize_text(question)
    aliases = {
        "lead penetration": "Lead Penetration",
        "perfect order": "Perfect Orders",
        "perfect orders": "Perfect Orders",
        "gross profit ue": "Gross Profit UE",
        "gross profit": "Gross Profit UE",
        "turbo adoption": "Turbo Adoption",
        "pro adoption": "Pro Adoption (Last Week Status)",
    }
    for alias, metric in aliases.items():
        if alias in q:
            return metric

    metrics = metrics_df.get_column("METRIC").drop_nulls().unique().to_list()
    metrics_norm = {m: _normalize_text(m) for m in metrics}
    for original, normalized in metrics_norm.items():
        if normalized in q:
            return original
    return None


def extract_context_state(
    question: str, metrics_df: pl.DataFrame, orders_df: pl.DataFrame
) -> Dict[str, str]:
    extracted: Dict[str, str] = {}
    country = _extract_country_code(question)
    zone = _extract_zone(question, metrics_df, orders_df)
    metric = _extract_metric(question, metrics_df)
    if country:
        extracted["country"] = country
    if zone:
        extracted["zone"] = zone
    if metric:
        extracted["metric"] = metric
    return extracted


def _format_response(
    intent: str,
    result_df: pl.DataFrame,
    analysis: str,
    result_md: str,
    code: str,
    next_step: str,
) -> str:
    insight = summarize_intent(intent, result_df)
    confidence_label, confidence_reason = confidence_score(result_df, intent)
    return (
        "### Resumen ejecutivo\n"
        f"- **Qué pasó:** {insight['what_happened']}\n"
        f"- **Por qué importa:** {insight['why_it_matters']}\n"
        f"- **Confianza:** {confidence_label} ({confidence_reason})\n"
        f"- **Riesgo de interpretación:** {insight['risk_note']}\n\n"
        f"### Análisis\n{analysis}\n\n"
        f"### Resultado\n{result_md}\n\n"
        "### Código Polars utilizado\n"
        f"```python\n{code}\n```\n\n"
        f"### Siguiente paso operacional\n{next_step}"
    )


def _build_payload(
    intent: str,
    result_df: pl.DataFrame,
    analysis: str,
    code: str,
    next_step: str,
    chart: Optional[dict] = None,
    context_updates: Optional[Dict[str, str]] = None,
) -> dict:
    return {
        "output": _format_response(
            intent=intent,
            result_df=result_df,
            analysis=analysis,
            result_md=_to_markdown(result_df),
            code=code,
            next_step=next_step,
        ),
        "chart": chart,
        "intent": intent,
        "context_updates": context_updates or {},
        "result_data": _as_records(result_df, max_rows=200),
    }


def try_route(
    question: str,
    datasets: dict[str, pl.DataFrame],
    context_state: Optional[Dict[str, str]] = None,
) -> Optional[dict]:
    metrics_df = datasets["metrics"]
    orders_df = datasets["orders"]
    q = _normalize_text(question)
    context_state = context_state or {}
    detected_context = extract_context_state(question, metrics_df, orders_df)

    if _has_any(q, ["enfocar", "enfoque", "focus", "centrar", "centrarnos"]) and detected_context:
        context_df = pl.DataFrame([detected_context])
        context_desc = ", ".join(f"{k}={v}" for k, v in detected_context.items())
        return _build_payload(
            intent="set_context",
            result_df=context_df,
            analysis=f"Contexto actualizado para siguientes consultas: {context_desc}.",
            code="# Context update only (sin consulta de datos)",
            next_step="Ahora puedes hacer una pregunta de comparación, tendencia o ranking y usaré este contexto.",
            chart=None,
            context_updates=detected_context,
        )

    if _has_any(q, ["lead penetration"]) and _has_any(
        q, ["top", "5", "mayor", "mas alto", "mas alta", "mejores", "ranking", "highest"]
    ):
        code = (
            "result = metrics_df.filter(pl.col('METRIC') == 'Lead Penetration')"
            ".sort('L0W_ROLL', descending=True).select(['ZONE', 'L0W_ROLL']).head(5)"
        )
        result = (
            metrics_df.filter(pl.col("METRIC") == "Lead Penetration")
            .sort("L0W_ROLL", descending=True)
            .select(["ZONE", "L0W_ROLL"])
            .head(5)
        )
        return _build_payload(
            intent="top_lead_penetration",
            result_df=result,
            analysis="Top 5 zonas por Lead Penetration en semana actual (L0W_ROLL).",
            code=code,
            next_step="Revisar playbooks comerciales en esas zonas y replicarlos en zonas adyacentes.",
            chart={
                "type": "bar",
                "title": "Top 5 zonas por Lead Penetration (L0W)",
                "x": "ZONE",
                "y": "L0W_ROLL",
                "data": _as_records(result),
            },
            context_updates=detected_context,
        )

    if _has_any(q, ["perfect order", "perfect orders"]) and _has_any(q, ["wealthy", "non wealthy", "compar", "vs"]):
        country = _extract_country_code(question)
        if not country:
            country = context_state.get("country")
        if country:
            base = metrics_df.filter(
                (pl.col("COUNTRY") == country) & (pl.col("METRIC") == "Perfect Orders")
            )
            result = base.group_by("ZONE_TYPE").agg(
                pl.col("L0W_ROLL").mean().alias("avg_perfect_orders")
            )
            code = (
                f"result = metrics_df.filter((pl.col('COUNTRY') == '{country}') "
                "& (pl.col('METRIC') == 'Perfect Orders')).group_by('ZONE_TYPE')"
                ".agg(pl.col('L0W_ROLL').mean().alias('avg_perfect_orders'))"
            )
            return _build_payload(
                intent="perfect_orders_by_zone_type",
                result_df=result,
                analysis=f"Comparación de Perfect Orders entre Wealthy vs Non Wealthy en {country}.",
                code=code,
                next_step="Si la brecha es alta, priorizar intervención operativa en el segmento rezagado.",
                chart={
                    "type": "bar",
                    "title": f"Perfect Orders por tipo de zona ({country})",
                    "x": "ZONE_TYPE",
                    "y": "avg_perfect_orders",
                    "data": _as_records(result),
                },
                context_updates={**detected_context, "country": country, "metric": "Perfect Orders"},
            )

    if _has_any(q, ["lead penetration"]) and _has_any(q, ["promedio", "average", "mean"]) and _has_any(q, ["pais", "country", "countries"]):
        result = (
            metrics_df.filter(pl.col("METRIC") == "Lead Penetration")
            .group_by("COUNTRY")
            .agg(pl.col("L0W_ROLL").mean().alias("avg_lead_penetration"))
            .sort("avg_lead_penetration", descending=True)
        )
        code = (
            "result = metrics_df.filter(pl.col('METRIC') == 'Lead Penetration')"
            ".group_by('COUNTRY').agg(pl.col('L0W_ROLL').mean().alias('avg_lead_penetration'))"
            ".sort('avg_lead_penetration', descending=True)"
        )
        return _build_payload(
            intent="avg_lead_by_country",
            result_df=result,
            analysis="Promedio actual de Lead Penetration por país.",
            code=code,
            next_step="Enfocar coaching comercial en países bajo promedio regional.",
            chart={
                "type": "bar",
                "title": "Lead Penetration promedio por país",
                "x": "COUNTRY",
                "y": "avg_lead_penetration",
                "data": _as_records(result),
            },
            context_updates=detected_context,
        )

    if _has_any(q, ["lead penetration"]) and _has_any(q, ["perfect order", "perfect orders"]) and _has_any(q, ["alto", "high"]) and _has_any(q, ["bajo", "low"]):
        lead = (
            metrics_df.filter(pl.col("METRIC") == "Lead Penetration")
            .group_by("ZONE")
            .agg(pl.col("L0W_ROLL").mean().alias("lead_penetration"))
        )
        perfect = (
            metrics_df.filter(pl.col("METRIC") == "Perfect Orders")
            .group_by("ZONE")
            .agg(pl.col("L0W_ROLL").mean().alias("perfect_orders"))
        )
        joined = lead.join(perfect, on="ZONE", how="inner")
        lp_q75 = joined.select(pl.col("lead_penetration").quantile(0.75)).item(0, 0)
        po_q25 = joined.select(pl.col("perfect_orders").quantile(0.25)).item(0, 0)
        result = joined.filter(
            (pl.col("lead_penetration") >= lp_q75) & (pl.col("perfect_orders") <= po_q25)
        ).sort(["lead_penetration", "perfect_orders"], descending=[True, False])
        code = (
            "lead = metrics_df.filter(pl.col('METRIC') == 'Lead Penetration').group_by('ZONE')"
            ".agg(pl.col('L0W_ROLL').mean().alias('lead_penetration'))\n"
            "perfect = metrics_df.filter(pl.col('METRIC') == 'Perfect Orders').group_by('ZONE')"
            ".agg(pl.col('L0W_ROLL').mean().alias('perfect_orders'))\n"
            "joined = lead.join(perfect, on='ZONE', how='inner')\n"
            "lp_q75 = joined.select(pl.col('lead_penetration').quantile(0.75)).item(0, 0)\n"
            "po_q25 = joined.select(pl.col('perfect_orders').quantile(0.25)).item(0, 0)\n"
            "result = joined.filter((pl.col('lead_penetration') >= lp_q75) & "
            "(pl.col('perfect_orders') <= po_q25))"
        )
        return _build_payload(
            intent="high_lead_low_perfect",
            result_df=result,
            analysis="Se identifican zonas con fuerte penetración comercial pero fricción en calidad operativa.",
            code=code,
            next_step="Priorizar mejora de calidad/logística en estas zonas para capturar demanda ya instalada.",
            chart={
                "type": "scatter",
                "title": "Zonas: alto Lead Penetration y bajo Perfect Orders",
                "x": "lead_penetration",
                "y": "perfect_orders",
                "label": "ZONE",
                "data": _as_records(result),
            },
            context_updates=detected_context,
        )

    if _has_any(q, ["evolucion", "evolution", "tendencia", "trend", "historico", "historial"]) and _has_any(
        q, ["ultimas 8 semanas", "ultimas semanas", "ultimas", "8 semanas", "l8w", "l0w"]
    ):
        zone = _extract_zone(question, metrics_df, orders_df)
        metric = _extract_metric(question, metrics_df)
        if not zone:
            zone = context_state.get("zone")
        if not metric:
            metric = context_state.get("metric")
        if zone and metric:
            row = (
                metrics_df.filter((pl.col("ZONE") == zone) & (pl.col("METRIC") == metric))
                .select(["L8W_ROLL", "L7W_ROLL", "L6W_ROLL", "L5W_ROLL", "L4W_ROLL", "L3W_ROLL", "L2W_ROLL", "L1W_ROLL", "L0W_ROLL"])
                .head(1)
            )
            if row.height > 0:
                long_df = row.melt(variable_name="WEEK", value_name="VALUE")
                code = (
                    "result = metrics_df.filter((pl.col('ZONE') == zone) & (pl.col('METRIC') == metric))"
                    ".select(['L8W_ROLL','L7W_ROLL','L6W_ROLL','L5W_ROLL','L4W_ROLL','L3W_ROLL','L2W_ROLL','L1W_ROLL','L0W_ROLL'])"
                    ".head(1).melt(variable_name='WEEK', value_name='VALUE')"
                )
                return _build_payload(
                    intent="trend_8w",
                    result_df=long_df,
                    analysis=f"Tendencia de {metric} en {zone} para las últimas 8 semanas.",
                    code=code,
                    next_step="Confirmar con el owner de zona si la trayectoria requiere plan de mejora o escalamiento.",
                    chart={
                        "type": "line",
                        "title": f"{metric} - {zone} (L8W a L0W)",
                        "x": "WEEK",
                        "y": "VALUE",
                        "data": _as_records(long_df),
                    },
                    context_updates={**detected_context, "zone": zone, "metric": metric},
                )

    if _has_any(q, ["orden", "orders"]) and _has_any(
        q, ["crecen", "crecimiento", "growth", "growing", "suben", "aumentan"]
    ) and _has_any(q, ["5 semanas", "ultimas 5 semanas", "l5w"]):
        base_growth = (
            orders_df.filter(
                pl.col("L5W").is_not_null()
                & pl.col("L0W").is_not_null()
                & (pl.col("L5W") > 0)
            )
            .with_columns(
                growth_5w=((pl.col("L0W") - pl.col("L5W")) / pl.col("L5W"))
            )
            .sort("growth_5w", descending=True)
            .head(10)
        )
        metrics_snapshot = (
            metrics_df.filter(
                pl.col("METRIC").is_in(["Perfect Orders", "Lead Penetration", "Gross Profit UE"])
            )
            .group_by(["COUNTRY", "CITY", "ZONE", "METRIC"])
            .agg(pl.col("L0W_ROLL").mean().alias("metric_l0"))
            .pivot(
                values="metric_l0",
                index=["COUNTRY", "CITY", "ZONE"],
                columns="METRIC",
            )
        )
        result = (
            base_growth.join(
                metrics_snapshot,
                on=["COUNTRY", "CITY", "ZONE"],
                how="left",
            )
            .select(
                [
                    "COUNTRY",
                    "CITY",
                    "ZONE",
                    "L5W",
                    "L0W",
                    "growth_5w",
                    "Perfect Orders",
                    "Lead Penetration",
                    "Gross Profit UE",
                ]
            )
        )
        code = (
            "result = orders_df.filter(pl.col('L5W').is_not_null() & pl.col('L0W').is_not_null() & (pl.col('L5W') > 0))"
            ".with_columns(growth_5w=((pl.col('L0W') - pl.col('L5W')) / pl.col('L5W'))).sort('growth_5w', descending=True).head(10)\n"
            "metrics_snapshot = metrics_df.filter(pl.col('METRIC').is_in(['Perfect Orders','Lead Penetration','Gross Profit UE']))"
            ".group_by(['COUNTRY','CITY','ZONE','METRIC']).agg(pl.col('L0W_ROLL').mean().alias('metric_l0'))"
            ".pivot(values='metric_l0', index=['COUNTRY','CITY','ZONE'], columns='METRIC')\n"
            "result = result.join(metrics_snapshot, on=['COUNTRY','CITY','ZONE'], how='left')"
        )
        return _build_payload(
            intent="orders_growth_5w",
            result_df=result,
            analysis="Top zonas por crecimiento de órdenes en 5 semanas (L5W a L0W).",
            code=code,
            next_step="Cruzar estas zonas con métricas de calidad para sostener crecimiento sin deteriorar experiencia.",
            chart={
                "type": "bar",
                "title": "Top crecimiento de órdenes (L5W a L0W)",
                "x": "ZONE",
                "y": "growth_5w",
                "data": _as_records(result),
            },
            context_updates=detected_context,
        )

    return None
