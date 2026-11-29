import re


def normalize_phone_number(value: str) -> str:
    """Normalize an international or Korean national number to E.164 form."""
    raw = value.strip()
    if not raw or not re.fullmatch(r"[+0-9(). -]+", raw):
        raise ValueError("phone number contains unsupported characters")
    if raw.count("+") > 1 or ("+" in raw and not raw.startswith("+")):
        raise ValueError("phone number has an invalid country code")
    digits = re.sub(r"\D", "", raw)
    if raw.startswith("+"):
        normalized = f"+{digits}"
    elif digits.startswith("0"):
        normalized = f"+82{digits[1:]}"
    else:
        raise ValueError("use an international number or a Korean national number")
    national_digits = normalized[1:]
    if not 8 <= len(national_digits) <= 15 or national_digits.startswith("0"):
        raise ValueError("phone number length is invalid")
    return normalized
