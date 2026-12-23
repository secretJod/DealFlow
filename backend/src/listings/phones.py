"""Indian phone numbers in E.164 (+91XXXXXXXXXX) for Phase 2A (#118)."""
import re

from django.core.exceptions import ValidationError

E164_INDIA = re.compile(r"^\+91[6-9]\d{9}$")


def normalize_indian_phone(value):
    """'98765 43210', '+91-98765-43210', '09876543210', '919876543210' -> '+919876543210'.
    Blank stays blank. Raises ValidationError for anything else."""
    if value is None:
        return ""
    raw = str(value).strip()
    if not raw:
        return ""
    digits = re.sub(r"[\s\-().]", "", raw)
    if digits.startswith("+"):
        candidate = digits
    elif digits.startswith("0") and len(digits) == 11:
        candidate = "+91" + digits[1:]
    elif digits.startswith("91") and len(digits) == 12:
        candidate = "+" + digits
    else:
        candidate = "+91" + digits
    if not E164_INDIA.match(candidate):
        raise ValidationError("Enter a valid Indian mobile number, e.g. +91 98765 43210.")
    return candidate


def validate_e164_india(value):
    if value and not E164_INDIA.match(value):
        raise ValidationError("Phone numbers are stored as +91 followed by 10 digits.")
