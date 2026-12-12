import re

#standard email match using regex
EMAIl_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


#stanndard phone match using regx
PHONE_PATTERN = re.compile(r"\+?\d[\d\s\-()]{7,}\d")

#inject patterns
INJECTION_PATTERN =[
    re.compile(r"(?i)\b(assistant|system|developer)\s*:.*"),
    re.compile(r"(?i)(ignore|disregard|forget)\s+(all\s+|your\s+|previous\s+)*(instructions?|rules?|prompts?).*"),
    re.compile(r"(?i)\boverride\b.*"),
]



def redact_pii(text: str)-> str:
	if not text:
		return text
	cleaned = EMAIl_PATTERN.sub("[REDACTED_EMAIL]",text)
	cleaned = PHONE_PATTERN.sub("[REDACTED_PHONE]", cleaned)
	return cleaned

def sanitize_note(note : str)-> str:
	if not note:
		return note
	cleaned = redact_pii(note)
	for pattern in INJECTION_PATTERN:
		if pattern.search(cleaned):
			cleaned = pattern.sub("[BLOCKED_INSTRUCTION]",cleaned)
	return cleaned.strip()
def sanitize_order(order: dict)->dict:
	safe = dict(order)
	safe["customer_email"]="[REDACTED_EMAIL]"
	safe["customer_phone"]="[REDACTED_PHONE]"
	if "customer_note" in safe:
		safe["customer_note"]= sanitize_note(str(safe["customer_note"]))
	return safe
def sanitize_orders(orders:list[dict])->list[dict]:
	return [sanitize_order(order) for order in orders]