import re


URGENT_NOTICE = (
    "This may need urgent medical help. Contact a doctor or go to a hospital now, "
    "and tell someone close to you. MyCare cannot assess emergencies."
)

_URGENT_PATTERNS = (
    re.compile(r"\b(?:trouble|difficulty|problems?)\s+breathing\b", re.IGNORECASE),
    re.compile(r"\b(?:can't|cannot|unable to)\s+breathe\b", re.IGNORECASE),
    re.compile(r"\bchest\s+pain\b", re.IGNORECASE),
    re.compile(r"\bconfusion\b", re.IGNORECASE),
    re.compile(r"\b(?:face|facial)\s+swelling\b|\bswelling\s+of (?:the )?face\b", re.IGNORECASE),
    re.compile(r"\bsevere\s+rash\b|\bwidespread\s+rash\b", re.IGNORECASE),
    re.compile(r"\b(?:fainting|fainted|passing out|passed out)\b", re.IGNORECASE),
    re.compile(r"\bshaking\s+with\s+sweating\b", re.IGNORECASE),
)
_NEGATION = re.compile(r"\b(?:no|not|never|without|denies?|don't|do not|didn't|did not)\b[^.!?]{0,32}$", re.IGNORECASE)


def contains_urgent_symptom(question: str) -> bool:
    for pattern in _URGENT_PATTERNS:
        for match in pattern.finditer(question):
            if not _NEGATION.search(question[max(0, match.start() - 40):match.start()]):
                return True
    return False
