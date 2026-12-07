from .hitl import open_saver
from .plan_execute import build_plan_execute
from .react_agent import build_react_agent, final_answer, new_request
from .run_task import VARIANT_TASK

DB = "agent_state.db"


def show_snapshot(graph, config, title: str):
    """Друкує знімок стану потоку: що далі, id чекпойнта, ключі, історія."""
    snap = graph.get_state(config)
    print(f"\n--- get_state(): {title} ---")
    print("next:", snap.next)
    print("checkpoint_id:", snap.config["configurable"]["checkpoint_id"])
    print("created_at:", snap.created_at)
    print("ключі стану:", list(snap.values))
    print("чекпойнтів у потоці:", len(list(graph.get_state_history(config))))
    return snap


def memory_between_requests(llm=None) -> None:
    print("\n########## 1. Пам'ять між запитами ##########")
    config = {"configurable": {"thread_id": "buyer-lviv"}}
    saver = open_saver(DB)
    saver.delete_thread("buyer-lviv") 

    graph = build_react_agent(llm=llm, checkpointer=saver)
    out = graph.invoke(new_request("Знайди бездротові навушники з шумозаглушенням до 3000 грн"), config)
    print("Запит 1 ->", final_answer(out))

    graph2 = build_react_agent(llm=llm, checkpointer=open_saver(DB))
    out = graph2.invoke(new_request("А скільки коштуватиме доставка першого з них до Львова?"), config)
    print("Запит 2 ->", final_answer(out))
    snap = show_snapshot(graph2, config, "після двох запитів")
    print("повідомлень у пам'яті:", len(snap.values["messages"]))


def resume_after_interrupt(llm=None) -> None:
    print("\n########## 2. Відновлення після переривання ##########")
    config = {"configurable": {"thread_id": "plan-crash"}}
    saver = open_saver(DB)
    saver.delete_thread("plan-crash")

    graph = build_plan_execute(llm=llm, checkpointer=saver)
    for update in graph.stream({"task": VARIANT_TASK}, config, stream_mode="updates", durability="sync"):
        node = next(iter(update))
        print("виконано вузол:", node)
        if node == "executor":
            print("💥 Імітуємо збій програми після першого кроку executor")
            break

    
    graph2 = build_plan_execute(llm=llm, checkpointer=open_saver(DB))
    snap = show_snapshot(graph2, config, "після збою")
    print(f"виконано кроків плану: {snap.values['current_step']} з {len(snap.values['plan'])}")

    out = graph2.invoke(None, config, durability="sync")
    plans = sum(e["type"] == "plan" for e in out["trajectory"])
    print(f"Відновлено. planner викликався {plans} раз(и), кроків виконано: {out['current_step']}")
    print("Відповідь:", out["final_answer"])
    show_snapshot(graph2, config, "після завершення")


def main(llm=None) -> None:
    memory_between_requests(llm)
    resume_after_interrupt(llm)


if __name__ == "__main__":
    main()