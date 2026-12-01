import re

PATTERN = re.compile(r"^\s*(\d{2}\.\d{2})\s*(?:MW)?\s*$", re.IGNORECASE)


def parse_optional_mw(text: str):
    match = PATTERN.fullmatch(text or "")
    return float(match.group(1)) if match else None
