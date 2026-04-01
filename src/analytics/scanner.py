import polars as pl
from typing import Optional


def generar_reporte(df: pl.DataFrame) -> str:
    columnas_base = ["ZONE", "METRIC"]
    columnas_tiempo = []
    if all(c in df.columns for c in ["L2W_VALUE", "L1W_VALUE", "L0W_VALUE"]):
        columnas_tiempo = ["L2W_VALUE", "L1W_VALUE", "L0W_VALUE"]
    elif all(c in df.columns for c in ["L2W_ROLL", "L1W_ROLL", "L0W_ROLL"]):
        columnas_tiempo = ["L2W_ROLL", "L1W_ROLL", "L0W_ROLL"]

    faltantes = [c for c in columnas_base if c not in df.columns]
    if not columnas_tiempo:
        faltantes.extend(["L2W_VALUE/L2W_ROLL", "L1W_VALUE/L1W_ROLL", "L0W_VALUE/L0W_ROLL"])
    if faltantes:
        return (
            "## 🚨 Anomalías Críticas (Semana Actual)\n"
            f"- ❌ Faltan columnas requeridas: {', '.join(faltantes)}\n\n"
            "## 📉 Tendencias en Deterioro (Últimas 3 Semanas)\n"
            "- ❌ No fue posible evaluar tendencias por columnas faltantes."
        )

    l2_col, l1_col, l0_col = columnas_tiempo

    data = df.with_columns(
        [
            pl.col(l2_col).cast(pl.Float64, strict=False),
            pl.col(l1_col).cast(pl.Float64, strict=False),
            pl.col(l0_col).cast(pl.Float64, strict=False),
        ]
    )

    # Evita división por cero y conserva nulos
    pct_l1_l0_expr = pl.when(pl.col(l1_col).abs() >= 0.05).then(
        (pl.col(l0_col) - pl.col(l1_col)) / pl.col(l1_col)
    ).otherwise(None)
    pct_l2_l0_expr = pl.when(pl.col(l2_col).abs() >= 0.05).then(
        (pl.col(l0_col) - pl.col(l2_col)) / pl.col(l2_col)
    ).otherwise(None)

    anomalias = (
        data.with_columns(pct_l1_l0=pct_l1_l0_expr)
        .filter(pl.col("pct_l1_l0") < -0.10)
        .select(["ZONE", "METRIC", l1_col, l0_col, "pct_l1_l0"])
        .sort(["ZONE", "pct_l1_l0"], descending=[False, False])
        .group_by("ZONE")
        .head(5)
    )

    tendencias = (
        data.with_columns(pct_l2_l0=pct_l2_l0_expr)
        .filter((pl.col(l2_col) > pl.col(l1_col)) & (pl.col(l1_col) > pl.col(l0_col)))
        .select(["ZONE", "METRIC", l2_col, l1_col, l0_col, "pct_l2_l0"])
        .sort(["ZONE", "pct_l2_l0"], descending=[False, False])
        .group_by("ZONE")
        .head(5)
    )

    # Benchmarking: divergencia contra mediana de pares comparables (COUNTRY + ZONE_TYPE + METRIC)
    benchmark = data.group_by(["COUNTRY", "ZONE_TYPE", "METRIC"]).agg(
        benchmark_median=pl.col(l0_col).median()
    )
    benchmarking = (
        data.select(["COUNTRY", "CITY", "ZONE", "ZONE_TYPE", "METRIC", l0_col])
        .join(benchmark, on=["COUNTRY", "ZONE_TYPE", "METRIC"], how="left")
        .with_columns(
            benchmark_gap=pl.when(pl.col("benchmark_median").abs() >= 0.05)
            .then((pl.col(l0_col) - pl.col("benchmark_median")) / pl.col("benchmark_median"))
            .otherwise(None)
        )
        .filter(pl.col("benchmark_gap").abs() >= 0.15)
        .sort("benchmark_gap")
        .group_by("COUNTRY")
        .head(5)
    )

    # Correlaciones: relaciones entre métricas clave a nivel zona
    correlations_lines = []
    metric_pairs = [
        ("Lead Penetration", "Perfect Orders"),
        ("Lead Penetration", "Gross Profit UE"),
        ("Perfect Orders", "Gross Profit UE"),
    ]
    zona_metric_l0 = data.group_by(["ZONE", "METRIC"]).agg(
        val=pl.col(l0_col).mean()
    )
    for m1, m2 in metric_pairs:
        pair = zona_metric_l0.filter(pl.col("METRIC").is_in([m1, m2])).pivot(
            values="val", index="ZONE", columns="METRIC"
        )
        if m1 in pair.columns and m2 in pair.columns and pair.height >= 8:
            corr_val = (
                pair.select(pl.corr(pl.col(m1), pl.col(m2)).alias("corr"))
                .item(0, 0)
            )
            if corr_val is not None:
                correlations_lines.append((m1, m2, corr_val))

    # Oportunidades: alto Lead Penetration con bajo Perfect Orders
    zona_scores = zona_metric_l0.filter(
        pl.col("METRIC").is_in(["Lead Penetration", "Perfect Orders"])
    ).pivot(values="val", index="ZONE", columns="METRIC")
    oportunidades = pl.DataFrame()
    if "Lead Penetration" in zona_scores.columns and "Perfect Orders" in zona_scores.columns:
        lp_q75 = zona_scores.select(
            pl.col("Lead Penetration").quantile(0.75, interpolation="nearest")
        ).item(0, 0)
        po_q25 = zona_scores.select(
            pl.col("Perfect Orders").quantile(0.25, interpolation="nearest")
        ).item(0, 0)
        oportunidades = (
            zona_scores.filter(
                (pl.col("Lead Penetration") >= lp_q75) & (pl.col("Perfect Orders") <= po_q25)
            )
            .sort(["Lead Penetration", "Perfect Orders"], descending=[True, False])
            .head(10)
        )

    def format_num(value: Optional[float]) -> str:
        if value is None:
            return "N/A"
        return f"{value:.2f}"

    def format_pct(value: Optional[float]) -> str:
        if value is None:
            return "N/A"
        return f"{value:.1%}"

    def severity_label(score: float) -> str:
        if score >= 0.35:
            return "CRITICO"
        if score >= 0.20:
            return "ALTO"
        return "MEDIO"

    # Priorización ejecutiva: ranking transversal por severidad estimada.
    hallazgos_priorizados = []
    for r in (
        anomalias.sort("pct_l1_l0")
        .head(10)
        .iter_rows(named=True)
    ):
        score = abs(float(r["pct_l1_l0"])) if r["pct_l1_l0"] is not None else 0.0
        hallazgos_priorizados.append(
            {
                "categoria": "Anomalía WoW",
                "entidad": f"{r['ZONE']} | {r['METRIC']}",
                "detalle": f"{format_num(r[l1_col])} -> {format_num(r[l0_col])} ({format_pct(r['pct_l1_l0'])})",
                "score": score,
            }
        )
    for r in (
        tendencias.sort("pct_l2_l0")
        .head(10)
        .iter_rows(named=True)
    ):
        score = abs(float(r["pct_l2_l0"])) if r["pct_l2_l0"] is not None else 0.0
        hallazgos_priorizados.append(
            {
                "categoria": "Tendencia 3W",
                "entidad": f"{r['ZONE']} | {r['METRIC']}",
                "detalle": f"{format_num(r[l2_col])} -> {format_num(r[l0_col])} ({format_pct(r['pct_l2_l0'])})",
                "score": score,
            }
        )
    for r in (
        benchmarking.with_columns(abs_gap=pl.col("benchmark_gap").abs())
        .sort("abs_gap", descending=True)
        .head(10)
        .iter_rows(named=True)
    ):
        score = abs(float(r["benchmark_gap"])) if r["benchmark_gap"] is not None else 0.0
        hallazgos_priorizados.append(
            {
                "categoria": "Benchmark gap",
                "entidad": f"{r['COUNTRY']} | {r['ZONE']} | {r['METRIC']}",
                "detalle": f"actual {format_num(r[l0_col])} vs benchmark {format_num(r['benchmark_median'])} ({format_pct(r['benchmark_gap'])})",
                "score": score,
            }
        )
    for r in oportunidades.iter_rows(named=True):
        lead_val = float(r["Lead Penetration"]) if r["Lead Penetration"] is not None else 0.0
        perfect_val = float(r["Perfect Orders"]) if r["Perfect Orders"] is not None else 0.0
        score = max(0.0, lead_val) + max(0.0, 1 - perfect_val)
        hallazgos_priorizados.append(
            {
                "categoria": "Oportunidad",
                "entidad": str(r["ZONE"]),
                "detalle": f"Lead {format_num(r['Lead Penetration'])} | Perfect {format_num(r['Perfect Orders'])}",
                "score": score / 2,
            }
        )
    hallazgos_priorizados = sorted(
        hallazgos_priorizados,
        key=lambda x: x["score"],
        reverse=True,
    )
    hallazgos_unicos = []
    seen = set()
    for h in hallazgos_priorizados:
        key = (h["categoria"], h["entidad"])
        if key in seen:
            continue
        seen.add(key)
        hallazgos_unicos.append(h)
        if len(hallazgos_unicos) >= 5:
            break
    hallazgos_priorizados = hallazgos_unicos

    hallazgos_resumen = []
    if anomalias.height > 0:
        hallazgos_resumen.append(
            f"{anomalias.height} señales de caída WoW >10% en métricas críticas."
        )
    if tendencias.height > 0:
        hallazgos_resumen.append(
            f"{tendencias.height} casos con deterioro sostenido de 3 semanas."
        )
    if benchmarking.height > 0:
        hallazgos_resumen.append(
            f"{benchmarking.height} desvíos relevantes contra benchmark de pares comparables."
        )
    if oportunidades.height > 0:
        hallazgos_resumen.append(
            f"{oportunidades.height} zonas con alto Lead Penetration y bajo Perfect Orders (oportunidad de conversión/calidad)."
        )

    lineas = ["## 🧭 Resumen Ejecutivo"]
    if not hallazgos_resumen:
        lineas.append("- ✅ No se detectaron hallazgos críticos con las reglas actuales.")
    else:
        for h in hallazgos_resumen[:5]:
            lineas.append(f"- {h}")
    lineas.append("")
    lineas.append("### Top 5 Hallazgos Priorizados (Severidad/Impacto)")
    if not hallazgos_priorizados:
        lineas.append("- ✅ Sin hallazgos priorizados para escalar.")
    else:
        for idx, h in enumerate(hallazgos_priorizados, start=1):
            sev = severity_label(float(h["score"]))
            lineas.append(
                f"- {idx}. [{sev}] **{h['categoria']}** - {h['entidad']}: {h['detalle']}"
            )

    lineas.append("")
    lineas.append("## 🚨 Anomalías Críticas (Semana Actual)")
    if anomalias.height == 0:
        lineas.append("- ✅ Sin anomalías críticas detectadas.")
    else:
        for zona in sorted(anomalias.get_column("ZONE").unique().to_list()):
            lineas.append(f"- **Zona: {zona}**")
            bloque = anomalias.filter(pl.col("ZONE") == zona)
            for r in bloque.iter_rows(named=True):
                lineas.append(
                    f"  - **{r['METRIC']}**: {format_num(r[l1_col])} → {format_num(r[l0_col])} "
                    f"(**{format_pct(r['pct_l1_l0'])}**)"
                )
            lineas.append("  - Recomendación: activar revisión táctica con Owner local de la zona.")

    lineas.append("")
    lineas.append("## 📉 Tendencias en Deterioro (Últimas 3 Semanas)")
    if tendencias.height == 0:
        lineas.append("- ✅ Sin tendencias de deterioro detectadas.")
    else:
        for zona in sorted(tendencias.get_column("ZONE").unique().to_list()):
            lineas.append(f"- **Zona: {zona}**")
            bloque = tendencias.filter(pl.col("ZONE") == zona)
            for r in bloque.iter_rows(named=True):
                lineas.append(
                    f"  - **{r['METRIC']}**: {format_num(r[l2_col])} → {format_num(r[l1_col])} → "
                    f"{format_num(r[l0_col])} (deterioro acumulado: **{format_pct(r['pct_l2_l0'])}**)"
                )
            lineas.append("  - Recomendación: diseñar plan de recuperación de 2 semanas con meta por métrica.")

    lineas.append("")
    lineas.append("## 🧪 Benchmarking (Pares Comparables)")
    if benchmarking.height == 0:
        lineas.append("- ✅ Sin desvíos materiales vs benchmark (±15%).")
    else:
        for country in sorted(benchmarking.get_column("COUNTRY").unique().to_list()):
            lineas.append(f"- **País: {country}**")
            bloque = benchmarking.filter(pl.col("COUNTRY") == country)
            for r in bloque.iter_rows(named=True):
                lineas.append(
                    f"  - **{r['ZONE']}** ({r['ZONE_TYPE']}) / {r['METRIC']}: "
                    f"actual {format_num(r[l0_col])} vs benchmark {format_num(r['benchmark_median'])} "
                    f"(gap **{format_pct(r['benchmark_gap'])}**)"
                )
            lineas.append("  - Recomendación: replicar playbooks de zonas top dentro del mismo segmento.")

    lineas.append("")
    lineas.append("## 🔗 Correlaciones Relevantes")
    if not correlations_lines:
        lineas.append("- ⚠️ No hay suficientes datos para correlaciones robustas en métricas clave.")
    else:
        for m1, m2, corr_val in correlations_lines:
            lineas.append(f"- **{m1} vs {m2}**: correlación {corr_val:.2f}")
        lineas.append("- Recomendación: priorizar palancas en la métrica líder con mayor correlación positiva.")

    lineas.append("")
    lineas.append("## 🚀 Oportunidades")
    if oportunidades.height == 0:
        lineas.append("- ✅ No se detectaron oportunidades claras con la regla actual.")
    else:
        for r in oportunidades.iter_rows(named=True):
            lineas.append(
                f"- **{r['ZONE']}**: Lead Penetration {format_num(r['Lead Penetration'])}, "
                f"Perfect Orders {format_num(r['Perfect Orders'])}"
            )
        lineas.append(
            "- Recomendación: enfocar intervención de calidad operativa en estas zonas para convertir demanda existente en mejores órdenes."
        )

    return "\n".join(lineas)