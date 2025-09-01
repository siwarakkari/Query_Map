from typing import List, Dict, Any
from app.application.ports import LLMPort, DatabaseMetadataPort, SynonymDictionaryPort
from app.domain.corrected_value import CorrectedValue

# Intent->SQL keyword mapping dictionary
INTENT_TO_SQL = {
    "filter": "where",
    "group": "group by",
    "sort": "order by",
    "limit": "limit",
    "aggregate_count": "aggregate",
    "aggregate_sum": "aggregate",
    "aggregate_avg": "aggregate",
    "aggregate_max": "aggregate",
    "aggregate_min": "aggregate",
    "select_field": "select",
    "date_range": "where",
    "join": "join",
    "distinct": "select distinct",
    "top": "order by + limit",
}

class NormalizeUserQuery:
    def __init__(self, llm: LLMPort, db_meta: DatabaseMetadataPort, dict_port: SynonymDictionaryPort):
        self.llm = llm
        self.db_meta = db_meta
        self.dict = dict_port

    async def run(self, user_query: str, columns_names) -> List[CorrectedValue]:
        # 1) Ask LLM to extract candidate (field, text, intent)
     
        candidates: List[Dict[str, Any]] = await self.llm.extract(user_query, columns_names)
        corrected: List[CorrectedValue] = []


        for c in candidates:
            field = c.get("field")
            text = c.get("text", "")
            intent = c.get("intent", "filter")

            # 2) Map intent -> SQL keyword
            keyword = INTENT_TO_SQL.get(intent, "unknown")

            # 3) Correct the value by looking up valid values (when applicable)
            correct_value = text
            if field:
                correct_value = await self.dict.find_closest(text, field)
                
            corrected.append(CorrectedValue(view=text, correct=correct_value, keyword=keyword, field=field))

        return corrected
