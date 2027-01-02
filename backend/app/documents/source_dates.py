import re
from datetime import date, datetime


def parse_quoted_date(value: str | None) -> date | None:
    if not value:
        return None
    text = " ".join(value.split())

    iso_match = re.search(r"\b\d{4}-\d{1,2}-\d{1,2}\b", text)
    if iso_match:
        try:
            year, month, day = (int(part) for part in iso_match.group().split("-"))
            return date(year, month, day)
        except ValueError:
            return None

    numeric_match = re.search(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b", text)
    if numeric_match:
        first, second, year = (int(part) for part in numeric_match.groups())
        if first > 12 and 1 <= second <= 12:
            day, month = first, second
        elif second > 12 and 1 <= first <= 12:
            month, day = first, second
        else:
            return None
        try:
            return date(year, month, day)
        except ValueError:
            return None

    for date_format in (
        "%B %d, %Y",
        "%b %d, %Y",
        "%B %d %Y",
        "%b %d %Y",
        "%d %B %Y",
        "%d %b %Y",
        "%d %B, %Y",
        "%d %b, %Y",
    ):
        try:
            return datetime.strptime(text, date_format).date()
        except ValueError:
            continue
    return None
