import sys

from .hitl import approve, open_saver, pending_risky_call, reject
from .react_agent import build_react_agent, final_answer, new_request, save_trajectory

REQUEST = ("Купи навушники Anker Soundcore Life Q30, 1 шт., доставка: Львів, відділення Нової пошти №12, "
           "оплата карткою")


def run(decision: str, llm=None) -> dict:
    print(f"\n########## HITL: {decision} ##########")
    thread_id = f"hitl-{decision}"
    config = {"configurable": {"thread_id": thread_id}}
    saver = open_saver("agent_state.db")
    saver.delete_thread(thread_id)
    graph = build_react_agent(llm=llm, checkpointer=saver)

    graph.invoke(new_request(REQUEST), config)
    call = pending_risky_call(graph, config)
    if call is None:
        print("Агент не дійшов до place_order:", final_answer(graph.get_state(config).values))
        return graph.get_state(config).values
    print("⏸ Граф зупинився. next =", graph.get_state(config).next)
    print("Агент хоче виконати:", call["name"], call["args"])

    if decision == "ask":  
        decision = input("approve / reject? ").strip().lower()
    out = approve(graph, config) if decision == "approve" else reject(graph, config, "покупець передумав")
    print("Результат інструмента:", out["messages"][-2].content)
    print("Відповідь агента:", final_answer(out))
    return out


def main(llm=None) -> None:
    decisions = sys.argv[1:] or ["approve", "reject"]
    logs = {d: run(d, llm)["trajectory"] for d in decisions}
    save_trajectory(logs, "trajectory_hitl.json")
    print("\nЗбережено: trajectory_hitl.json")


if __name__ == "__main__":
    main()