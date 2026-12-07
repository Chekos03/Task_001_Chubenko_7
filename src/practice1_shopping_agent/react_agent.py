import json
import operator
import os
import time
from datetime import datetime
from typing import Annotated, Literal, TypedDict

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from .knowledge import search_knowledge
from .tools import RISKY_TOOLS, SAFE_TOOLS, err

load_dotenv()


MAX_STEPS = 10
TIMEOUT_S = 120
MAX_REPEATS = 2


SYSTEM_PROMPT = """Ти — Shopping-агент українського інтернет-магазину навушників.
Правила:
1. Ціни, наявність, доставку і знижки бери ТІЛЬКИ з інструментів. Нічого не вигадуй і не рахуй сам:
   повну вартість з доставкою рахує shipping_cost (передай item_price), знижку — discount_calculator.
2. Для порад і пояснень (що таке ANC, кодеки, гарантія, повернення, який тип обрати) викликай search_knowledge.
3. product_id бери з результатів product_search (формат HP-123).
4. Якщо товару немає в наявності — скажи про це і запропонуй альтернативу.
5. place_order викликай, лише коли користувач прямо просить купити чи замовити. Підтвердження людини
   система запитає сама: не питай його текстом, просто виклич інструмент.
6. Не повторюй виклик з тими самими аргументами: використовуй уже отриманий результат.
Відповідай українською, коротко, з цінами в грн."""


class ReactState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]   
    steps: int                                            
    elapsed_s: float                                      
    seen_calls: list[str]                                
    repeats: int                                          
    stop_reason: str                                      
    trajectory: Annotated[list[dict], operator.add]       


def get_llm():
    """LLM OpenAI; імпорт усередині, щоб тести працювали без ключа."""
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(model=os.getenv("OPENAI_MODEL", "gpt-5.4-mini"), timeout=60, max_retries=2)

def log_event(kind: str, **data) -> dict:
    """Один запис траєкторії з часом"""
    return {"time": datetime.now().isoformat(timespec="seconds"), "type": kind, **data}

def call_key(call: dict) -> str:
    """Відбиток виклику: назва + аргументи. Однаковий відбиток = повтор"""
    return call["name"] + json.dumps(call["args"], sort_keys=True, ensure_ascii=False)

def new_request(text: str) -> dict:
    """Вхід для нового запиту: лічильники захистів обнуляються"""
    return {"messages": [HumanMessage(content=text)], "steps": 0, "elapsed_s": 0.0,
            "seen_calls": [], "repeats": 0, "stop_reason": ""}


def build_react_agent(llm=None, tools=None, risky_tools=None, checkpointer=None):
    """Збирає граф agent -> tools/risky_tools -> agent."""
    tools = tools if tools is not None else [*SAFE_TOOLS, search_knowledge]
    risky_tools = risky_tools if risky_tools is not None else RISKY_TOOLS
    by_name = {t.name: t for t in [*tools, *risky_tools]}
    risky_names = {t.name for t in risky_tools}
    model = (llm or get_llm()).bind_tools([*tools, *risky_tools], parallel_tool_calls=False)

    def agent_node(state: ReactState) -> dict:
        """Думає LLM: або викликає інструмент, або дає відповідь. Спершу перевіряє захисти."""
        steps, elapsed = state.get("steps", 0), state.get("elapsed_s", 0.0)
        reason = ""
        if steps >= MAX_STEPS:
            reason = f"max_steps: використано всі {MAX_STEPS} кроків"
        elif elapsed >= TIMEOUT_S:
            reason = f"timeout: агент працює {elapsed:.0f} с із {TIMEOUT_S}"
        elif state.get("repeats", 0) >= MAX_REPEATS:
            reason = f"repeat: LLM {state['repeats']} рази повторила той самий виклик"
        if reason:
            text = f"Зупиняюсь ({reason}). Відповідь неповна: див. результати інструментів вище."
            return {"messages": [AIMessage(content=text)], "stop_reason": reason,
                    "trajectory": [log_event("stop", step=steps, reason=reason)]}

        started = time.perf_counter()
        response = model.invoke([SystemMessage(content=SYSTEM_PROMPT), *state["messages"]])
        seconds = time.perf_counter() - started
        event = log_event("llm", step=steps + 1, seconds=round(seconds, 2),
                          tool_calls=[{"name": c["name"], "args": c["args"]} for c in response.tool_calls],
                          text=response.text[:500])
        return {"messages": [response], "steps": steps + 1,
                "elapsed_s": elapsed + seconds, "trajectory": [event]}

    def execute_calls(state: ReactState, approved: bool) -> dict:
        """Виконує виклики з останнього повідомлення LLM; повтори не виконує."""
        started = time.perf_counter()
        seen, repeats = list(state.get("seen_calls", [])), state.get("repeats", 0)
        messages, events = [], []
        for call in state["messages"][-1].tool_calls:
            key = call_key(call)
            is_repeat = key in seen
            if is_repeat:
                repeats += 1
                content = err("Повторний виклик з тими самими аргументами. Використай попередній результат.")
            elif call["name"] not in by_name:
                content = err(f"Інструмента {call['name']} не існує")
            else:
                seen.append(key)
                try:
                    content = by_name[call["name"]].invoke(call["args"])
                except Exception as e:  
                    content = err(f"Збій інструмента: {e}")
            result = json.loads(content)
            messages.append(ToolMessage(content=content, tool_call_id=call["id"], name=call["name"]))
            events.append(log_event("tool", step=state.get("steps", 0), name=call["name"], args=call["args"],
                                    status=result["status"], result=result,
                                    repeat=is_repeat,
                                    approved_by_human=approved or None))
        seconds = time.perf_counter() - started
        return {"messages": messages, "seen_calls": seen, "repeats": repeats,
                "elapsed_s": state.get("elapsed_s", 0.0) + seconds, "trajectory": events}
    
    def tools_node(state: ReactState) -> dict:
        return execute_calls(state, approved=False)

    def risky_tools_node(state: ReactState) -> dict:
        return execute_calls(state, approved=True)

    def route(state: ReactState) -> Literal["tools", "risky_tools", "__end__"]:
        last = state["messages"][-1]
        if not getattr(last, "tool_calls", None):
            return END
        if any(c["name"] in risky_names for c in last.tool_calls):
            return "risky_tools"
        return "tools"

    builder = StateGraph(ReactState)
    builder.add_node("agent", agent_node)
    builder.add_node("tools", tools_node)
    builder.add_node("risky_tools", risky_tools_node)
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", route)
    builder.add_edge("tools", "agent")
    builder.add_edge("risky_tools", "agent")
    return builder.compile(checkpointer=checkpointer, interrupt_before=["risky_tools"])


def final_answer(state: dict) -> str:
    """Текст останнього повідомлення агента."""
    return state["messages"][-1].text


def save_trajectory(data: dict, path: str = "trajectory.json") -> None:
    """Записує траєкторію у JSON-файл (кирилиця читається, відступи для людини)."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)