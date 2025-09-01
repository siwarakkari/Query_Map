from typing import List, Dict, Any, Protocol

class LLMPort(Protocol):
    async def extract(self, query: str,columns_names) -> List[Dict[str, Any]]:
        """Return a list of {field, text, intent} candidates from the user query."""
        ...

class DatabaseMetadataPort(Protocol):
    async def get_values(self, field: str) -> List[str]:
        """Return distinct/valid values for a given field from the DB (or cache)."""
        ...

class SynonymDictionaryPort(Protocol):
    async def find_closest(self, view: str, candidates) -> str:
        """Return the closest match for 'view' among 'candidates'."""
        ...
