from fakes import ScriptedLLM, answer, tool_call
from practice1_shopping_agent.plan_execute import Plan, ReplanDecision, build_plan_execute


def test_replan_when_product_out_of_stock():
    llm = ScriptedLLM(
        structured=[
            Plan(goal="Вибрати навушники", steps=["Перевір наявність HP-103 у Rozetka", "Дай рекомендацію"]),
            ReplanDecision(action="replan", reasoning="HP-103 немає", updated_steps=["Перевір HP-106 у Rozetka"]),
            ReplanDecision(action="finish", reasoning="готово", answer="Беріть HP-106 у Rozetka."),
        ],
        chat=[
            tool_call("stock_check", product_id="HP-103", store="Rozetka"), answer("HP-103: 0 шт."),
            tool_call("stock_check", product_id="HP-106", store="Rozetka"), answer("HP-106: 4 шт."),
        ],
    )
    out = build_plan_execute(llm=llm).invoke({"task": "Порадь навушники"})
    assert out["plan"] == ["Перевір наявність HP-103 у Rozetka", "Перевір HP-106 у Rozetka"]
    assert out["replans"] == 1 and out["completed"]
    assert out["final_answer"] == "Беріть HP-106 у Rozetka."
    assert [e["type"] for e in out["trajectory"] if e["type"] in ("plan", "execute", "replan_decision")] == [
        "plan", "execute", "replan_decision", "execute", "replan_decision"]