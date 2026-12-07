import operator
from typing import Annotated, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field, field_validator

from .knowledge import search_knowledge
from .react_agent import build_react_agent, final_answer, get_llm, log_event, new_request
from .tools import SAFE_TOOLS

MAX_REPLANS = 2


class Plan(BaseModel):
    """План виконання задачі."""
    goal: str = Field(description="Ціль задачі одним реченням")
    steps: list[str] = Field(description="2–6 кроків; кожен — конкретна дія, не більше 4 викликів інструментів")

    @field_validator("steps")
    @classmethod
    def clean_steps(cls, v: list[str]) -> list[str]:
        v = [s.strip() for s in v if s.strip()]
        if not 1 <= len(v) <= 6:
            raise ValueError("у плані має бути від 1 до 6 кроків")
        return v


class ReplanDecision(BaseModel):
    """Рішення replanner після кожного кроку."""
    action: Literal["continue", "replan", "finish"] = Field(
        description="continue — наступний крок; replan — замінити решту кроків; finish — відповісти користувачу")
    updated_steps: list[str] | None = Field(default=None, description="Нові кроки замість решти (лише для replan)")
    reasoning: str = Field(description="Коротке пояснення рішення")
    answer: str = Field(default="", description="Підсумкова відповідь користувачу (лише для finish)")


class PlanExecuteState(TypedDict):
    task: str                                         
    plan: list[str]                                   
    current_step: int                                 
    results: list[str]                                
    replans: int                                      
    react_steps: int                                  
    completed: bool
    final_answer: str
    trajectory: Annotated[list[dict], operator.add]   


def format_results(results: list[str]) -> str:
    return "\n".join(results) if results else "(ще нічого не виконано)"


def build_plan_execute(llm=None, checkpointer=None):
    llm = llm or get_llm()
    tools = [*SAFE_TOOLS, search_knowledge]
    executor_agent = build_react_agent(llm=llm, tools=tools, risky_tools=[])
    tool_list = "\n".join(f"- {t.name}: {t.description.splitlines()[0]}" for t in tools)

    def planner_node(state: PlanExecuteState) -> dict:
        """Складає план через structured output (Pydantic-модель Plan)."""
        prompt = (f"Ти плануєш роботу Shopping-агента магазину навушників.\n"
                  f"Задача користувача: {state['task']}\n\nІнструменти:\n{tool_list}\n\n"
                  f"Склади план із 2–6 кроків. Кожен крок — конкретна дія, якій вистачить до 4 викликів "
                  f"інструментів. Останній крок — порівняти варіанти і дати рекомендацію.")
        plan = llm.with_structured_output(Plan).invoke(prompt)
        return {"plan": plan.steps, "current_step": 0, "results": [], "replans": 0, "react_steps": 0,
                "completed": False, "final_answer": "",
                "trajectory": [log_event("plan", goal=plan.goal, steps=plan.steps)]}

    def executor_node(state: PlanExecuteState) -> dict:
        """Виконує ОДИН крок плану вкладеним ReAct-агентом."""
        idx = state["current_step"]
        step = state["plan"][idx]
        prompt = (f"Загальна задача: {state['task']}\n"
                  f"Результати попередніх кроків:\n{format_results(state['results'])}\n\n"
                  f"Виконай ТІЛЬКИ цей крок: {step}\n"
                  f"Наприкінці коротко перелічи знайдені факти з цифрами (id, ціни, наявність).")
        out = executor_agent.invoke(new_request(prompt))
        answer = final_answer(out)
        sub_events = [{**e, "phase": "executor", "plan_step": idx + 1} for e in out["trajectory"]]
        return {"current_step": idx + 1,
                "results": [*state["results"], f"Крок {idx + 1} ({step}): {answer}"],
                "react_steps": state["react_steps"] + out["steps"],
                "trajectory": [log_event("execute", plan_step=idx + 1, step=step, react_steps=out["steps"],
                                         stop_reason=out["stop_reason"], answer=answer[:800]), *sub_events]}

    def replanner_node(state: PlanExecuteState) -> dict:
        """Оцінює прогрес: continue / replan / finish."""
        plan, idx = state["plan"], state["current_step"]
        remaining = plan[idx:]
        prompt = (f"Задача користувача: {state['task']}\nПлан: {plan}\n"
                  f"Виконано кроків: {idx} з {len(plan)}\nРезультати:\n{format_results(state['results'])}\n"
                  f"Залишилось: {remaining if remaining else 'нічого'}\n\n"
                  f"Якщо результати ламають решту плану (наприклад, товару немає в наявності) — replan: "
                  f"дай нові кроки замість решти (наприклад, перевірити альтернативу). "
                  f"Якщо кроків не залишилось або ціль досягнута — finish і напиши відповідь користувачу "
                  f"з цінами з результатів. Інакше — continue.")
        decision = llm.with_structured_output(ReplanDecision).invoke(prompt)
        event = log_event("replan_decision", action=decision.action, reasoning=decision.reasoning,
                          updated_steps=decision.updated_steps)

        if decision.action == "replan" and decision.updated_steps and state["replans"] < MAX_REPLANS:
            return {"plan": plan[:idx] + decision.updated_steps, "replans": state["replans"] + 1,
                    "trajectory": [event]}
        if decision.action == "finish" or not remaining:
            answer = decision.answer or format_results(state["results"])
            return {"completed": True, "final_answer": answer, "trajectory": [event]}
        return {"trajectory": [event]}

    def route_after_replanner(state: PlanExecuteState) -> Literal["executor", "__end__"]:
        return END if state["completed"] else "executor"

    builder = StateGraph(PlanExecuteState)
    builder.add_node("planner", planner_node)
    builder.add_node("executor", executor_node)
    builder.add_node("replanner", replanner_node)
    builder.add_edge(START, "planner")
    builder.add_edge("planner", "executor")
    builder.add_edge("executor", "replanner")
    builder.add_conditional_edges("replanner", route_after_replanner)
    return builder.compile(checkpointer=checkpointer)