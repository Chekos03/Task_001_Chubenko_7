import json
import os
import time
from datetime import datetime

from .plan_execute import build_plan_execute
from .react_agent import build_react_agent, final_answer, get_llm, new_request, save_trajectory

VARIANT_TASK = ("Знайди 3 найкращих варіанти бездротових навушників до 3000 грн: порівняй ціни, "
                "перевір наявність, порахуй повну вартість з доставкою до Львова, запропонуй оптимальний вибір.")


def count_tools(trajectory: list[dict]) -> tuple[int, int]:
    """Скільки викликів інструментів і скільки з них з помилкою."""
    tools = [e for e in trajectory if e["type"] == "tool"]
    return len(tools), sum(e["status"] == "error" for e in tools)


def run_react(llm) -> dict:
    """Чистий ReAct: один агент виконує всю задачу."""
    agent = build_react_agent(llm=llm, risky_tools=[])
    started = time.perf_counter()
    out = agent.invoke(new_request(VARIANT_TASK))
    calls, errors = count_tools(out["trajectory"])
    return {"answer": final_answer(out), "llm_calls": out["steps"], "tool_calls": calls, "tool_errors": errors,
            "seconds": round(time.perf_counter() - started, 1), "stop_reason": out["stop_reason"] or "ok",
            "trajectory": out["trajectory"]}


def run_plan_execute(llm) -> dict:
    """Plan-and-Execute: planner -> executor (ReAct) -> replanner."""
    graph = build_plan_execute(llm=llm)
    started = time.perf_counter()
    out = graph.invoke({"task": VARIANT_TASK})
    calls, errors = count_tools(out["trajectory"])
    decisions = sum(e["type"] == "replan_decision" for e in out["trajectory"])
    return {"answer": out["final_answer"], "plan": out["plan"], "replans": out["replans"],
            "llm_calls": 1 + decisions + out["react_steps"], 
            "tool_calls": calls, "tool_errors": errors,
            "seconds": round(time.perf_counter() - started, 1), "stop_reason": "ok" if out["completed"] else "incomplete",
            "trajectory": out["trajectory"]}


def write_graphs(llm, path: str = "graphs.md") -> None:
    """Бонус: візуалізація графів через draw_mermaid()."""
    react = build_react_agent(llm=llm).get_graph().draw_mermaid()
    plan = build_plan_execute(llm=llm).get_graph().draw_mermaid()
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# Графи агентів\n\n## ReAct\n\n```mermaid\n{react}```\n\n## Plan-and-Execute\n\n```mermaid\n{plan}```\n")


def main(llm=None) -> None:
    llm = llm or get_llm()
    print("Задача:", VARIANT_TASK)
    runs = {}
    for name, runner in (("react", run_react), ("plan_execute", run_plan_execute)):
        print(f"\n=== {name} ===")
        runs[name] = runner(llm)
        print(runs[name]["answer"])

    save_trajectory({"task": VARIANT_TASK, "model": os.getenv("OPENAI_MODEL", "gpt-5.4-mini"),
                     "created": datetime.now().isoformat(timespec="seconds"), "runs": runs})
    write_graphs(llm)

    print("\n=== Порівняння ReAct vs Plan-and-Execute ===")
    print(f"{'метрика':<14}{'ReAct':>12}{'Plan&Exec':>12}")
    for key in ("llm_calls", "tool_calls", "tool_errors", "seconds", "stop_reason"):
        print(f"{key:<14}{str(runs['react'][key]):>12}{str(runs['plan_execute'][key]):>12}")
    print("\nЗбережено: trajectory.json, graphs.md")


if __name__ == "__main__":
    main()