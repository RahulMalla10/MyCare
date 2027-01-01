import re


_GREETING = re.compile(
    r"^(?:hi(?:\s+there)?|hello(?:\s+there)?|hey(?:\s+there)?|greetings|"
    r"good\s+(?:morning|afternoon|evening)|thanks?|thank\s+you|"
    r"how\s+are\s+you(?:\s+today)?|what\s+can\s+you\s+do)[!?.\s]*$",
    re.IGNORECASE,
)

_MEDICAL_HINT = re.compile(
    r"\b(?:medicine|medicines|medication|medications|drug|dose|dosage|prescription|"
    r"report|document|lab|blood|glucose|sugar|hba1c|cholesterol|ldl|hdl|"
    r"triglyceride|kidney|creatinine|thyroid|allergy|allergies|symptom|symptoms|"
    r"pain|doctor|visit|appointment|hospital|health|history|vaccine|vaccination|"
    r"diagnosis|illness|condition|treatment|follow.?up)\b",
    re.IGNORECASE,
)

_OUT_OF_CONTEXT = re.compile(
    r"\b(?:weather|joke|story|poem|movie|song|music|game|sport|football|cricket|"
    r"recipe|cook|cooking|travel|holiday|news|politics|election|stock|crypto|"
    r"programming|python|code|translate|translation|capital|country|math|calculate|"
    r"tell me about|write me|help me with)\b",
    re.IGNORECASE,
)

_BROAD_HEALTH_REQUEST = re.compile(
    r"\b(?:all|every|complete|overall)\b.{0,60}\b(?:my\s+)?"
    r"(?:records?|documents?|health|condition|medical history)\b|"
    r"\b(?:overall|general)\s+(?:state|condition|picture)\s+of\s+my\s+health\b|"
    r"\b(?:tell me about|describe|summari[sz]e|explain|how is|what is)\s+"
    r"(?:my\s+)?(?:overall\s+)?(?:health(?:\s+condition)?|medical history|condition)\b",
    re.IGNORECASE,
)


def is_comprehensive_health_question(question: str) -> bool:
    return bool(_BROAD_HEALTH_REQUEST.search(question))


def general_chat_answer(question: str) -> str | None:
    text = " ".join(question.strip().split())
    if not text:
        return None

    if _MEDICAL_HINT.search(text):
        return None

    if _GREETING.fullmatch(text):
        return (
            "Hello! I’m Ask MyCare. I can help with medical reports and documents, "
            "lab results, visit history, and medicine tracking. "
            "Ask me a report-related question or a question about your medicines."
        )

    if _OUT_OF_CONTEXT.search(text):
        return (
            "I’m here to help with report-related questions and medicine tracking. "
            "I don’t have context for that request; ask me about your documents, "
            "lab results, appointments, health history, or medicines."
        )

    return None
