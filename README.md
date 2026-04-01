# Rappi Ops Assistant

Sistema de análisis conversacional y reporte ejecutivo para operaciones, construido sobre datos de zonas, métricas y órdenes.

## 1) Alcance

La solución permite:
- responder preguntas de negocio en lenguaje natural con resultados reproducibles;
- generar un reporte automático de hallazgos operativos;
- exportar resultados (CSV/PDF/Markdown);
- enviar reporte por correo (SMTP o webhook n8n).

## 2) Arquitectura

### Flujo principal
1. Carga de datos multi-hoja desde `data/rappi_ops_metrics.xlsx`.
2. Motor de consulta con dos rutas:
   - **Ruta determinística**: resuelve intents conocidos con Polars.
   - **Ruta de respaldo**: cuando no hay match, construye y ejecuta código validado.
3. Render en Streamlit con tablas, gráficos y recomendaciones operativas.

### Módulos
- `app.py`: UI, chat, reporte, exportación y envío por correo.
- `src/data/loader.py`: lectura de hojas `RAW_INPUT_METRICS`, `RAW_ORDERS`, `RAW_SUMMARY`.
- `src/engine/router.py`: intents determinísticos, contexto conversacional y payload de gráficos.
- `src/engine/agent.py`: orquestación de router + ruta de respaldo.
- `src/engine/insights.py`: resumen ejecutivo, confianza y riesgo de interpretación.
- `src/engine/prompts.py`: plantillas de instrucciones para ruta de respaldo.
- `src/engine/tools.py`: normalización, parsing y ejecución controlada.
- `src/analytics/scanner.py`: reporte automático por categorías con priorización de hallazgos.
- `src/utils/exporters.py`: exportación CSV/PDF.
- `src/utils/notifier.py`: envío de reportes por SMTP o webhook n8n.
- `tests/test_router_regression.py`: regresión de intents.

## 3) Datos

Archivo: `data/rappi_ops_metrics.xlsx`

Hojas utilizadas:
- `RAW_INPUT_METRICS`
  - `COUNTRY, CITY, ZONE, ZONE_TYPE, ZONE_PRIORITIZATION, METRIC, L8W_ROLL...L0W_ROLL`
- `RAW_ORDERS`
  - `COUNTRY, CITY, ZONE, METRIC, L8W...L0W`
- `RAW_SUMMARY`
  - diccionario/resumen de columnas.

## 4) Requisitos cubiertos del caso

### Bot conversacional
- filtrado (top zonas por métrica);
- comparaciones (segmento, país);
- tendencias temporales (L8W a L0W);
- agregaciones (promedios por país);
- análisis multivariable;
- inferencia de crecimiento de órdenes (L5W a L0W);
- manejo de contexto conversacional (`country`, `zone`, `metric`);
- sugerencias operativas en cada respuesta.

### Sistema de insights automáticos
- anomalías WoW;
- tendencias de deterioro (3 semanas);
- benchmarking por pares comparables;
- correlaciones de métricas clave;
- oportunidades de intervención;
- resumen ejecutivo con **Top 5 hallazgos priorizados** por severidad/impacto.

## 5) Ejecución local

1. Instalar dependencias:
```bash
pip3 install -r requirements.txt
```

2. Configurar variables en `.env`:
```env
OPENAI_API_KEY=...
```

3. Iniciar aplicación:
```bash
python3 -m streamlit run app.py
```

## 6) Configuración de envío de correo

### webhook n8n
```env
EMAIL_MODE=webhook
N8N_WEBHOOK_URL=https://tu-n8n/webhook/rappi-ops-email
```

Payload enviado al webhook:
```json
{
  "to_email": "destino@correo.com",
  "subject": "Rappi Ops Assistant - Reporte Ejecutivo",
  "body_markdown": "..."
}
```

## 7) Tests

Ejecutar regresión:
```bash
python3 -m unittest tests/test_router_regression.py
```

Cobertura actual:
- intents obligatorios del caso;
- variantes de lenguaje;
- payload de gráficos;
- follow-ups con contexto.

## 8) Guía de demo (rápida)

Prompts recomendados:
1. `¿Cuáles son las 5 zonas con mayor Lead Penetration esta semana?`
2. `Compara Perfect Order entre zonas Wealthy y Non Wealthy en México`
3. `¿Cuál es el promedio de Lead Penetration por país?`
4. `Muestra la evolución de Gross Profit UE en Chapinero últimas 8 semanas`
5. `¿Qué zonas tienen alto Lead Penetration pero bajo Perfect Order?`
6. `¿Cuáles son las zonas que más crecen en órdenes en las últimas 5 semanas y qué podría explicar el crecimiento?`

## 9) Decisiones técnicas clave

- Ruta determinística primero para mejorar consistencia y reducir costo.
- Ruta de respaldo para consultas fuera de catálogo.
- Separación por responsabilidades para facilitar mantenimiento.
- Exportación y notificación desacopladas del motor de análisis.

## 10) Limitaciones conocidas

- Las consultas totalmente abiertas pueden depender de la ruta de respaldo.
- El matching de entidades (zona/métrica) es por reglas y puede ampliarse con matching difuso.
- El envío por correo depende de credenciales/proveedor externo.

## 11) Seguridad operativa

- No incluir llaves ni credenciales en código o commits.
- Usar exclusivamente `.env`/credenciales seguras.
- Rotar llaves si fueron expuestas.
