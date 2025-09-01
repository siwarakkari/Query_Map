from typing import Dict, Any, TypedDict
from app.application.normalize_user_query import NormalizeUserQuery
from app.adapters.outbound.llm_openai_adapter import LLMOpenAIAdapter
from app.adapters.outbound.synonym_dictionary import SynonymDictionary
from app.adapters.outbound.vectordb_adapter import VectorDBAdapter


class Services(TypedDict):
    normalize_use_case: NormalizeUserQuery

def build_app_services() -> Services:
    # Outbound adapters
    llm = LLMOpenAIAdapter()
    vector_db = VectorDBAdapter()
    dict_port = SynonymDictionary(vector_db)

    # Use case
    normalize = NormalizeUserQuery(llm=llm, db_meta=vector_db, dict_port=dict_port)

    return Services(
        normalize_use_case=normalize,
    )
