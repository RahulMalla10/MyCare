import re
from datetime import datetime


_GREETING = re.compile(
    r"^(?:(?:ok(?:ay)?|well|so)\s+)*(?:hi|hello|hey|greetings)"
    r"(?:\s+(?:there|bot|mycare))?[!?.\s]*$|"
    r"^(?:good\s+(?:morning|afternoon|evening))"
    r"(?:\s+(?:there|bot|mycare))?[!?.\s]*$|"
    r"^(?:thanks?|thank\s+you|how\s+are\s+you(?:\s+today)?)"
    r"(?:\s+(?:there|bot|mycare))?[!?.\s]*$",
    re.IGNORECASE,
)
_DATE_QUESTION = re.compile(
    r"\bwhat(?:\s+is|'s|s)\s+(?:(?:the|today'?s)\s+)?(?:date|day)"
    r"(?:\s+today)?\b|"
    r"\bwhat\s+(?:day|date)\s+is\s+it\b|"
    r"\bwhat\s+is\s+today(?:'s)?(?:\s+date)?\b",
    re.IGNORECASE,
)
_RECORD_REFERENCE = re.compile(
    r"\b(?:my|mine|our)\s+(?:own\s+)?"
    r"(?:(?:last|latest|current|previous|past|recent|old|new|upcoming|next|daily)\s+)?"
    r"(?:health|medical|records?|documents?|reports?|lab reports?|history|condition|diagnosis|"
    r"results?|blood tests?|lab results?|test results?|medicines?|medications?|"
    r"prescriptions?|allergies|symptoms?|appointments?|visits?|doctor|clinician|"
    r"diabetes|hypertension|glucose|blood sugar|hba1c|a1c|cholesterol|ldl|hdl|"
    r"triglycerides?|creatinine|kidney|thyroid|blood pressure|bp|pulse|heart rate|"
    r"temperature|oxygen|bmi|weight|height|illness|disease|habits|lifestyle|activity)\b|"
    r"\b(?:this|that|the attached|the uploaded|the saved)\s+"
    r"(?:medical\s+)?(?:record|document|report|result|measurement|lab|prescription)\b|"
    r"\b(?:in|from|according to|based on)\s+(?:(?:my|this|the attached|the uploaded)\s+)?"
    r"(?:medical\s+)?(?:records?|documents?|reports?|lab results?|test results?)\b|"
    r"\bwhat\s+did\s+my\s+(?:doctor|clinician|report|records?)\b|"
    r"\bmy\s+(?:personal\s+)?(?:details?|profile|name|date of birth|age|habits?|lifestyle)\b",
    re.IGNORECASE,
)
_PERSONAL_HEALTH_REFERENCE = re.compile(
    r"\b(?:i have|i had|i was diagnosed with|i am diagnosed with|i feel)\b"
    r".{0,60}\b(?:health|condition|disease|diabetes|hypertension|symptom|pain|"
    r"allergy|medicine|medication|treatment)\b|"
    r"\b(?:should|can|may|could)\s+i\b.{0,60}\b(?:take|start|stop|change|"
    r"increase|decrease|skip|restart|resume)\b|"
    r"\bwhat\s+(?:medicine|medication|treatment)\s+should\s+i\s+(?:take|use)\b|"
    r"\bi(?:'m| am)\s+(?:currently\s+)?(?:taking|using)\b.{0,40}\b"
    r"(?:medicine|medication|drug|tablet|pill|dose)\b",
    re.IGNORECASE,
)
_IMPLICIT_RECORD_REQUEST = re.compile(
    r"\b(?:which|what)\s+(?:medicines?|medications?|prescriptions?|drugs?)\b"
    r".{0,60}\b(?:stopped|discontinued|started|prescribed|recommended|recorded|"
    r"changed|continued|taking)\b|"
    r"\b(?:latest|newest|last|previous|current)\s+(?:instructions?|recommendations?|"
    r"prescriptions?|doses?|dosages?)\b|"
    r"\b(?:stopped|discontinued|started|changed|increased|decreased)\b.{0,50}"
    r"\b(?:medicine|medication|prescription|drug)\b",
    re.IGNORECASE,
)
_FOLLOW_UP = re.compile(
    r"\b(?:that|those|it|they|the previous|the earlier|the older|the other one|"
    r"this result|same one|what about that|how about that)\b",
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


def is_record_question(question: str, *, has_record_context: bool = False) -> bool:
    if (
        _RECORD_REFERENCE.search(question)
        or _PERSONAL_HEALTH_REFERENCE.search(question)
        or _IMPLICIT_RECORD_REQUEST.search(question)
    ):
        return True
    return has_record_context and bool(_FOLLOW_UP.search(question))


def is_comprehensive_health_question(question: str) -> bool:
    return bool(_BROAD_HEALTH_REQUEST.search(question))


def general_chat_answer(question: str) -> str | None:
    text = " ".join(question.strip().split())
    if not text:
        return None

    if _GREETING.fullmatch(text):
        return (
            "Hello! I’m Ask MyCare. I can answer general questions and help explain "
            "your health records when you ask."
        )

    if _DATE_QUESTION.search(text):
        today = datetime.now().astimezone().date()
        return f"Today is {today:%A, %B} {today.day}, {today.year}."

    return None
