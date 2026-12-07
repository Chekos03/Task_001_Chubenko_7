import chromadb
from chromadb.utils.embedding_functions import OpenAIEmbeddingFunction
from langchain_core.tools import tool
from pydantic import BaseModel, Field, field_validator
from dotenv import load_dotenv

from .knowledge_docs import DOCS
from .tools import err, ok, validation_error_to_json

load_dotenv()

DB_PATH = "./chroma_db"
COLLECTION = "headphones_kb" 

_collection = None


def get_collection(embedding_function=None, path: str = DB_PATH) : 
    """Відкриває/створює колекцію на диску та додає документи"""
    global _collection
    if _collection is None:
        client = chromadb.PersistentClient(path=path)
        _collection = client.get_or_create_collection(
            name=COLLECTION,
            embedding_function=embedding_function or OpenAIEmbeddingFunction(
                api_key_env_var="OPENAI_API_KEY", model_name="text-embedding-3-small"),
        )
        _collection.upsert(ids=[i for i, _ in DOCS], documents=[t for _, t in DOCS])
    return _collection

class KnowledgeQuery(BaseModel):
    query: str = Field(description="Довідкове питання українською")
    top_k: int = Field(default=3, ge=1, le=5, description="Скільки документів повернути")

    @field_validator("query")
    @classmethod
    def query_not_empty(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 3:
            raise ValueError("питання занадто коротке")
        return v


@tool(args_schema=KnowledgeQuery)
def search_knowledge(query: str, top_k: int = 3) -> str:
    """Пошук у базі знань про вибір навушників: ANC, кодеки (LDAC, AAC), типи навушників,
    батарея, Bluetooth і multipoint, рейтинг брендів, поради покупцям, гарантія, повернення, вологозахист.
    Використовуй для порад і пояснень. НЕ використовуй для цін, наявності чи доставки.
    """
    try:
        result = get_collection().query(query_texts=[query], n_results=top_k)
    except Exception as e:  # наприклад, немає ключа OpenAI або мережі
        return err(f"База знань недоступна: {e}")
    docs = [{"id": i, "text": t} for i, t in zip(result["ids"][0], result["documents"][0])]
    return ok({"query": query, "documents": docs})


search_knowledge.handle_validation_error = validation_error_to_json

