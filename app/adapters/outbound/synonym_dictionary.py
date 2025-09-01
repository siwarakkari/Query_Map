from typing import List, Dict
from rapidfuzz import process, fuzz

from .vectordb_adapter import VectorDBAdapter

class SynonymDictionary:
    
    def __init__(self, vector_db_adapter: VectorDBAdapter):
        self.vector_db = vector_db_adapter

    async def find_closest(self, view: str, field: str):
        return await self.vector_db.find_closest(field, view)