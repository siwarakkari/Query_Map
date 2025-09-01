from dataclasses import dataclass
from typing import Optional

@dataclass(frozen=True)
class CorrectedValue:
    view: str               # user phrase
    correct: str            # true DB value (or normalized field)
    keyword: str            # sql keyword mapping: where, group by, order by, limit, aggregate, ...
    field: Optional[str] = None
   
