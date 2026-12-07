import sqlite3

from langchain_core.messages import ToolMessage
from langgraph.checkpoint.sqlite import SqliteSaver

from .react_agent import log_event
from .tools import err


def open_saver(path: str = "agent_state.db") -> SqliteSaver:
    """SqliteSaver на файлі: стан переживає перезапуск програми."""
    return SqliteSaver(sqlite3.connect(path, check_same_thread=False))


def pending_risky_call(graph, config) -> dict | None:
    """Якщо граф зупинився перед risky_tools — повертає виклик, який чекає рішення."""
    snapshot = graph.get_state(config)
    if "risky_tools" not in snapshot.next:
        return None
    return snapshot.values["messages"][-1].tool_calls[0]


def approve(graph, config) -> dict:
    """Людина погодила: просто продовжуємо граф з того місця, де він став."""
    return graph.invoke(None, config)


def reject(graph, config, reason: str) -> dict:
    """Людина відхилила: замість виконання підставляємо результат 'відхилено'
    так, ніби його повернув вузол risky_tools, і продовжуємо до agent."""
    call = pending_risky_call(graph, config)
    graph.update_state(
        config,
        {"messages": [ToolMessage(content=err(f"ВІДХИЛЕНО людиною: {reason}. Замовлення НЕ оформлено."),
                                  tool_call_id=call["id"], name=call["name"])],
         "trajectory": [log_event("human_decision", decision="reject", reason=reason,
                                  tool=call["name"], args=call["args"])]},
        as_node="risky_tools",
    )
    return graph.invoke(None, config)