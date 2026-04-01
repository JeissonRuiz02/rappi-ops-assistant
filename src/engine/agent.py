import polars as pl
from typing import Any, Dict
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from src.engine.constants import (
    DEFAULT_ANALYSIS_BRIEF,
    DEFAULT_NEXT_STEP,
    EXECUTION_ERROR_MSG,
    INVALID_QUESTION_MSG,
    MODEL_NAME,
    MODEL_TEMPERATURE,
)
from src.engine.prompts import build_planner_prompt, build_repair_prompt
from src.engine.router import extract_context_state, try_route
from src.engine.tools import (
    build_context,
    execute_polars_code,
    extract_json,
    history_to_text,
    normalize_code,
)
from src.utils.hellpers import format_agent_output


class PolarsOpsAgent:
    def __init__(self, datasets: Dict[str, pl.DataFrame], llm: ChatOpenAI):
        self.datasets = datasets
        self.llm = llm
        self.context = build_context(datasets)

    def invoke(self, payload):
        if isinstance(payload, dict):
            question = str(payload.get("input", "")).strip()
            chat_history = payload.get("chat_history", [])
            context_state = payload.get("context_state", {}) or {}
        else:
            question = str(payload).strip()
            chat_history = []
            context_state = {}

        if not question:
            return {"output": INVALID_QUESTION_MSG}

        extracted_context = extract_context_state(
            question,
            self.datasets["metrics"],
            self.datasets["orders"],
        )
        merged_context = {**context_state, **extracted_context}

        routed = try_route(question, self.datasets, context_state=merged_context)
        if routed is not None:
            return routed

        history_text = history_to_text(chat_history)
        planner_prompt = build_planner_prompt()
        context_hint = (
            f"\n\nContexto conversacional activo: country={context_state.get('country')}, "
            f"zone={context_state.get('zone')}, metric={context_state.get('metric')}"
            if merged_context
            else ""
        )

        plan_messages = [
            SystemMessage(content=planner_prompt),
            HumanMessage(content=f"Historial:\n{history_text}\n\nPregunta actual:\n{question}{context_hint}"),
        ]
        plan_raw = self.llm.invoke(plan_messages).content

        try:
            plan: Dict[str, Any] = extract_json(str(plan_raw))
            code = str(plan.get("polars_code", "")).strip()
            analysis_brief = str(plan.get("analysis_brief", "")).strip()
            operational_next_step = str(plan.get("operational_next_step", "")).strip()
            if not code:
                raise ValueError("El modelo no devolvió `polars_code`.")
            code = normalize_code(code)
            try:
                result_kind, result_text = execute_polars_code(self.datasets, code)
            except Exception as first_err:
                repair_messages = [
                    SystemMessage(content=build_repair_prompt()),
                    HumanMessage(
                        content=(
                            f"Pregunta: {question}\n\n"
                            f"Código a corregir:\n{code}\n\n"
                            f"Error: {type(first_err).__name__}: {first_err}"
                        )
                    ),
                ]
                repaired_raw = self.llm.invoke(repair_messages).content
                repaired = extract_json(str(repaired_raw))
                code = normalize_code(str(repaired.get("polars_code", "")))
                result_kind, result_text = execute_polars_code(self.datasets, code)
        except Exception as err:
            return {
                "output": EXECUTION_ERROR_MSG.format(
                    error_type=type(err).__name__,
                    error_message=str(err),
                )
            }

        output = format_agent_output(
            analysis=analysis_brief or DEFAULT_ANALYSIS_BRIEF,
            result_text=result_text,
            code=code,
            next_step=operational_next_step or DEFAULT_NEXT_STEP,
        )
        return {"output": output, "context_updates": merged_context}


def crear_agente(df: pl.DataFrame):
    load_dotenv()
    llm = ChatOpenAI(model=MODEL_NAME, temperature=MODEL_TEMPERATURE)
    datasets = {
        "metrics": df,
        "orders": pl.DataFrame(),
        "summary": pl.DataFrame(),
    }
    return PolarsOpsAgent(datasets=datasets, llm=llm)


def crear_agente_multi_dataset(datasets: Dict[str, pl.DataFrame]):
    load_dotenv()
    llm = ChatOpenAI(model=MODEL_NAME, temperature=MODEL_TEMPERATURE)
    return PolarsOpsAgent(datasets=datasets, llm=llm)
