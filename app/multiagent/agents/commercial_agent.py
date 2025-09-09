import logging
from typing import List, Dict, Any
from app.application.normalize_user_query import NormalizeUserQuery
from app.domain.corrected_value import CorrectedValue
from app.adapters.outbound.llm_openai_adapter import LLMOpenAIAdapter
from app.adapters.outbound.vectordb_adapter import VectorDBAdapter
from app.adapters.outbound.synonym_dictionary import SynonymDictionary
from app.adapters.outbound.vectordb_adapter import vector_db_adapter


try:
    llm = LLMOpenAIAdapter()  
    db_meta = VectorDBAdapter()  
    syn_dict = SynonymDictionary(vector_db_adapter)
    normalizer = NormalizeUserQuery(llm, db_meta, syn_dict)
except Exception as e:
    logging.getLogger(__name__).exception("Failed to initialize normalizer for commercial_agent: %s", e)
    normalizer = None


async def normalize_commercial(query: str) -> List[Dict[str, Any]]:
    """
    Normalize a user query for the 'commercial_license' table.
    Calls NormalizeUserQuery.run and returns list of dicts.
    """
    if normalizer is None:
        raise RuntimeError("Normalizer not initialized in commercial_agent")

    columns = await db_meta.get_columns("commercial_license")

    corrected_objs: List[CorrectedValue] = await normalizer.run(query, columns)

    result: List[Dict[str, Any]] = []
    for cv in corrected_objs:
        if hasattr(cv, "dict"):
            result.append(cv.dict())
        elif hasattr(cv, "__dict__"):
            result.append({k: v for k, v in cv.__dict__.items()})
        else:
            result.append(dict(cv))
    return result
