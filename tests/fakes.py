from itertools import count

from langchain_core.messages import AIMessage

_ids = count(1)


def tool_call(name: str, **args) -> AIMessage:
    """Відповідь LLM «виклич інструмент name з args»."""
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call_{next(_ids)}"}])


def answer(text: str) -> AIMessage:
    """Відповідь LLM без інструментів (фінальна)."""
    return AIMessage(content=text)


class ScriptedLLM:
    """chat — черга AIMessage для bind_tools().invoke(); structured — черга Pydantic-об'єктів."""

    def __init__(self, chat=None, structured=None):
        self.chat = list(chat or [])
        self.structured = list(structured or [])
        self.seen = []  

    def bind_tools(self, tools, **kwargs):
        return self

    def invoke(self, messages):
        self.seen.append(messages)
        return self.chat.pop(0)

    def with_structured_output(self, schema):
        llm = self

        class _Structured:
            def invoke(self, prompt):
                llm.seen.append(prompt)
                return llm.structured.pop(0)

        return _Structured()