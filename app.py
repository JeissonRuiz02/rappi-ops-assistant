import polars as pl
import plotly.graph_objects as go
import streamlit as st

from src.data.loader import cargar_datos_excel
from src.engine.agent import crear_agente_multi_dataset
from src.analytics.scanner import generar_reporte
from src.utils.exporters import markdown_to_plain_text, records_to_csv_bytes, text_to_pdf_bytes
from src.utils.notifier import send_report_email


st.set_page_config(page_title="Rappi Ops Assistant", page_icon="📊", layout="wide")


@st.cache_data
def cargar_datos() -> dict[str, pl.DataFrame]:
    return cargar_datos_excel("data/rappi_ops_metrics.xlsx")


def obtener_respuesta_agente(agent, prompt: str, chat_history=None) -> dict:
    payload = {
        "input": prompt,
        "chat_history": chat_history or [],
        "context_state": st.session_state.get("context_state", {}),
    }
    try:
        result = agent.invoke(payload)
    except Exception:
        result = agent.invoke(prompt)

    if isinstance(result, dict):
        output = ""
        for key in ("output", "answer", "result", "text"):
            if key in result:
                output = str(result[key])
                break
        if not output:
            output = str(result)
        return {
            "content": output,
            "chart": result.get("chart"),
            "context_updates": result.get("context_updates", {}),
            "intent": result.get("intent"),
            "result_data": result.get("result_data", []),
        }

    return {
        "content": str(result),
        "chart": None,
        "context_updates": {},
        "intent": None,
        "result_data": [],
    }


def render_chart(chart_spec: dict):
    if not chart_spec:
        return

    chart_type = chart_spec.get("type")
    title = chart_spec.get("title", "Chart")
    data = chart_spec.get("data", [])
    x_key = chart_spec.get("x")
    y_key = chart_spec.get("y")
    label_key = chart_spec.get("label")
    if not data or not x_key or not y_key:
        return

    x_vals = [row.get(x_key) for row in data]
    y_vals = [row.get(y_key) for row in data]

    if chart_type == "line":
        fig = go.Figure(data=go.Scatter(x=x_vals, y=y_vals, mode="lines+markers"))
    elif chart_type == "scatter":
        text_vals = [row.get(label_key, "") for row in data] if label_key else None
        fig = go.Figure(data=go.Scatter(x=x_vals, y=y_vals, mode="markers+text", text=text_vals))
    else:
        fig = go.Figure(data=go.Bar(x=x_vals, y=y_vals))

    fig.update_layout(title=title, xaxis_title=x_key, yaxis_title=y_key, height=360)
    st.plotly_chart(fig, use_container_width=True)


def render_export_buttons(msg: dict, key_prefix: str):
    result_data = msg.get("result_data", [])
    content = msg.get("content", "")
    if not result_data and not content:
        return

    col1, col2 = st.columns(2)
    if result_data:
        csv_bytes = records_to_csv_bytes(result_data)
        if csv_bytes:
            with col1:
                st.download_button(
                    "Exportar resultado CSV",
                    data=csv_bytes,
                    file_name=f"chat_result_{key_prefix}.csv",
                    mime="text/csv",
                    use_container_width=True,
                    key=f"csv_{key_prefix}",
                )
    if content:
        pdf_bytes = text_to_pdf_bytes(
            title="Rappi Ops Assistant - Respuesta",
            body_text=markdown_to_plain_text(content),
        )
        with col2:
            st.download_button(
                "Exportar respuesta PDF",
                data=pdf_bytes,
                file_name=f"chat_response_{key_prefix}.pdf",
                mime="application/pdf",
                use_container_width=True,
                key=f"pdf_{key_prefix}",
            )


def parse_markdown_sections(report_md: str) -> list[tuple[str, str]]:
    sections: list[tuple[str, str]] = []
    current_title = ""
    current_lines: list[str] = []

    for line in report_md.splitlines():
        if line.startswith("## "):
            if current_title:
                sections.append((current_title, "\n".join(current_lines).strip()))
            current_title = line.replace("## ", "", 1).strip()
            current_lines = []
        else:
            current_lines.append(line)
    if current_title:
        sections.append((current_title, "\n".join(current_lines).strip()))
    return sections


def render_readable_report(report_md: str):
    st.subheader("Reporte de Operaciones")
    sections = parse_markdown_sections(report_md)
    if not sections:
        st.markdown(report_md)
        return
    for idx, (title, content) in enumerate(sections):
        expanded = idx == 0
        with st.expander(title, expanded=expanded):
            st.markdown(content if content else "_Sin contenido._")


datasets = cargar_datos()
metrics_df = datasets["metrics"]
agent = crear_agente_multi_dataset(datasets)

st.title("Asistente de Operaciones Rappi")

with st.sidebar:
    st.header("Herramientas")
    if st.button("Generar Reporte de Operaciones", use_container_width=True):
        with st.spinner("Generando reporte..."):
            reporte_md = generar_reporte(metrics_df)
            st.session_state.last_report_md = reporte_md
    if st.session_state.get("last_report_md"):
        st.download_button(
            "Exportar reporte Markdown",
            data=st.session_state["last_report_md"].encode("utf-8"),
            file_name="rappi_ops_report.md",
            mime="text/markdown",
            use_container_width=True,
            key="download_report_md",
        )
        report_pdf = text_to_pdf_bytes(
            title="Rappi Ops Assistant - Reporte Ejecutivo",
            body_text=markdown_to_plain_text(st.session_state["last_report_md"]),
        )
        st.download_button(
            "Exportar reporte PDF",
            data=report_pdf,
            file_name="rappi_ops_report.pdf",
            mime="application/pdf",
            use_container_width=True,
            key="download_report_pdf",
        )
    with st.expander("Enviar reporte por email (bonus)"):
        target_email = st.text_input("Email destino", placeholder="name@company.com")
        if st.button("Enviar reporte", use_container_width=True, key="send_report_email_btn"):
            if not st.session_state.get("last_report_md"):
                st.warning("Primero genera el reporte para poder enviarlo.")
            elif not target_email:
                st.warning("Ingresa un email destino.")
            else:
                ok, message = send_report_email(
                    to_email=target_email,
                    subject="Rappi Ops Assistant - Reporte Ejecutivo",
                    body_markdown=st.session_state["last_report_md"],
                )
                if ok:
                    st.success(message)
                else:
                    st.error(message)
    st.divider()
    st.caption("Contexto conversacional activo")
    st.json(st.session_state.get("context_state", {}))

if st.session_state.get("last_report_md"):
    render_readable_report(st.session_state["last_report_md"])
    st.divider()

if "messages" not in st.session_state:
    st.session_state.messages = []
if "context_state" not in st.session_state:
    st.session_state.context_state = {}
if "last_report_md" not in st.session_state:
    st.session_state.last_report_md = ""

for idx, msg in enumerate(st.session_state.messages):
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("chart"):
            render_chart(msg["chart"])
        if msg["role"] == "assistant":
            render_export_buttons(msg, key_prefix=f"history_{idx}")

prompt = st.chat_input("Escribe tu consulta sobre operaciones...")

if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Pensando..."):
            respuesta_payload = obtener_respuesta_agente(agent, prompt, st.session_state.messages[:-1])
        st.markdown(respuesta_payload["content"])
        if respuesta_payload.get("chart"):
            render_chart(respuesta_payload["chart"])
        render_export_buttons(respuesta_payload, key_prefix=f"live_{len(st.session_state.messages)}")
    if respuesta_payload.get("context_updates"):
        st.session_state.context_state.update(respuesta_payload["context_updates"])

    st.session_state.messages.append(
        {
            "role": "assistant",
            "content": respuesta_payload["content"],
            "chart": respuesta_payload.get("chart"),
            "intent": respuesta_payload.get("intent"),
            "result_data": respuesta_payload.get("result_data", []),
        }
    )