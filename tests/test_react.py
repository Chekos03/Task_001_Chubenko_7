
import json
import sqlite3

from langgraph.checkpoint.sqlite import SqliteSaver

from fakes import ScriptedLLM, answer, tool_call
from practice1_shopping_agent.hitl import approve, pending_risky_call, reject
from practice1_shopping_agent.react_agent import MAX_STEPS, build_react_agent, new_request


def test_basic_react_loop():
    llm = ScriptedLLM(chat=[
        tool_call("price_compare", product_id="HP-106"),
        answer("Найдешевше Anker Life Q30 у Rozetka: 2799 грн."),
    ])
    out = build_react_agent(llm=llm).invoke(new_request("Де найдешевше Anker Life Q30?"))
    kinds = [m.type for m in out["messages"]]
    assert kinds == ["human", "ai", "tool", "ai"]                 
    assert json.loads(out["messages"][2].content)["data"]["cheapest"]["price"] == 2799
    assert out["steps"] == 2 and out["stop_reason"] == ""
    assert [e["type"] for e in out["trajectory"]] == ["llm", "tool", "llm"]


def test_repeat_detection_stops_agent():
    same = lambda: tool_call("stock_check", product_id="HP-103", store="Rozetka")
    llm = ScriptedLLM(chat=[same(), same(), same()])
    out = build_react_agent(llm=llm).invoke(new_request("Є Galaxy Buds FE?"))
    assert out["repeats"] == 2 and out["stop_reason"].startswith("repeat")
    repeated = [e for e in out["trajectory"] if e["type"] == "tool" and e["repeat"]]
    assert len(repeated) == 2   


def test_max_steps_limit():
    llm = ScriptedLLM(chat=[tool_call("product_search", query="навушники", max_price=1000 + i)
                            for i in range(20)])
    out = build_react_agent(llm=llm).invoke(new_request("шукай без кінця"))
    assert out["steps"] == MAX_STEPS and out["stop_reason"].startswith("max_steps")


def _hitl_graph(llm):
    saver = SqliteSaver(sqlite3.connect(":memory:", check_same_thread=False))
    return build_react_agent(llm=llm, checkpointer=saver)


ORDER = dict(product_id="HP-106", quantity=1, address="Львів, НП №12", payment_method="card")


def test_hitl_interrupts_and_approve_executes():
    llm = ScriptedLLM(chat=[tool_call("place_order", **ORDER), answer("Замовлення оформлено.")])
    graph, config = _hitl_graph(llm), {"configurable": {"thread_id": "t-approve"}}
    graph.invoke(new_request("Купи Anker Life Q30"), config)
    assert graph.get_state(config).next == ("risky_tools",)       
    assert pending_risky_call(graph, config)["name"] == "place_order"
    out = approve(graph, config)
    result = json.loads(out["messages"][-2].content)
    assert result["data"]["status"] == "paid"


def test_hitl_reject_does_not_execute():
    llm = ScriptedLLM(chat=[tool_call("place_order", **ORDER), answer("Добре, замовлення скасовано.")])
    graph, config = _hitl_graph(llm), {"configurable": {"thread_id": "t-reject"}}
    graph.invoke(new_request("Купи Anker Life Q30"), config)
    out = reject(graph, config, reason="передумав")
    result = json.loads(out["messages"][-2].content)
    assert result["status"] == "error" and "ВІДХИЛЕНО" in result["error"]
    assert not any(e["type"] == "tool" and e["name"] == "place_order" for e in out["trajectory"])


def test_timeout_stops_agent(monkeypatch):
    from practice1_shopping_agent import react_agent
    monkeypatch.setattr(react_agent, "TIMEOUT_S", 0)   
    llm = ScriptedLLM(chat=[answer("не має бути викликано")])
    out = build_react_agent(llm=llm).invoke(new_request("будь-що"))
    assert out["stop_reason"].startswith("timeout") and llm.seen == []