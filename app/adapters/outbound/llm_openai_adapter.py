import os, json, asyncio
from typing import List, Dict, Any
from openai import AzureOpenAI
from dotenv import load_dotenv

# Known intents - must match NormalizeUserQuery.INTENT_TO_SQL keys
KNOWN_INTENTS = [
    "filter", "group", "sort", "limit",
    "aggregate_count", "aggregate_sum", "aggregate_avg", "aggregate_max", "aggregate_min",
     "join", "top"
]


load_dotenv() 

class LLMOpenAIAdapter:
    def __init__(self, model: str = None):
        # api_key = os.environ.get("OPENAI_API_KEY")
        api_key = os.environ.get("AZURE_OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is not set")
        self.client = AzureOpenAI(
                    azure_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT"), 
                    api_key=os.getenv("AZURE_OPENAI_API_KEY"),  
                    api_version="2024-02-01"
)
        self.model = model or os.environ.get("AZURE_OPENAI_DEPLOYMENT_NAME")
        

    async def extract(self, query: str,columns_names) -> List[Dict[str, Any]]:
        system_prompt = (
         f"""You are an assistant that extracts query intents from Arabic text and converts them into strict JSON.
Think like an SQL query builder: Imagine you are creating an SQL SELECT statement. You should only identify and extract fields that you would actually use in the WHERE clause, GROUP BY clause, ORDER BY clause, or aggregate functions. Do not extract fields that would only appear in the SELECT clause without any operations.
Return only valid JSON without any extra text.
Output a list of objects in the format: [{{"field": <field name from the list>, "text": <user text>, "intent": <intent>}}].  
Allowed field names: {columns_names}.  
Allowed intents: {KNOWN_INTENTS}.

Important rules:
SQL Mindset: Only extract fields that indicate an operation (filter, aggregation, group, sort, top) - fields you would use in WHERE, GROUP BY, ORDER BY, or aggregate functions
Ignore main subjects: Do not extract the main subject of the query (e.g., "licenses", "employees", "reports") - these would only appear in FROM clause
Operation-focused: Focus only on fields that have conditions, groupings, sorting, or aggregation applied to them
NO DUPLICATE FIELDS: Each field name can appear only ONCE in the result. If a field has multiple operations mentioned (e.g., group by and sort by the same field), choose the MOST SPECIFIC intent and ignore duplicates
Intent Priority: When the same field appears multiple times, prioritize in this order: filter > group by > sort > aggregation
Precise mapping: Always map each operation to the correct field and intent
Empty when no operations: If no valid filtering/grouping/sorting fields are found, return an empty list []
Examples:  

Q: أعطني عدد الرخص التي تم إلغاؤها في الرياض حسب المدينة  
A: [{{"field": "LIC_STATUS", "text": "تم الغاؤها", "intent": "filter"}}, 
    {{"field": "REGION_NMAE", "text": "الرياض", "intent": "filter"}}, 
    {{"field": "CITY_NAME", "text": "حسب المدينة", "intent": "group"}}]  

""" )

        user_prompt = f"النص: {query}\nأعد فقط JSON."

        
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
        )

        content = resp.choices[0].message.content.strip()
        print(content)
        try:
            data = json.loads(content)
            print(data)
            if isinstance(data, list):
                # Normalize to allowed fields/intents only
                out = []
                for item in data:
                    field = item.get("field")
                    intent = item.get("intent")
                    text = item.get("text", "")
                    # if field not in columns_names or intent not in KNOWN_INTENTS:
                    #     continue
                    out.append({"field": field, "text": text, "intent": intent})
                return out
            else:
                return []
        except Exception:
            # If parsing fails, return empty list (use-case can handle gracefully)
            return []
