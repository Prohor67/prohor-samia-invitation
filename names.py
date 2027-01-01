"""Name normalization shared by admin writes and guest lookups, plus text cleaning.

normalize_name():
  1. convert to str and trim
  2. Unicode NFKC
  3. casefold (locale independent), then NFKC again because folding can decompose
  4. keep only letters (L*) and combining marks (M*); spaces, digits, punctuation,
     symbols and invisible joiners are dropped
  5. reject if no letter remains, or if the raw input is longer than MAX_NAME
"""

import unicodedata

MAX_NAME = 60
MAX_MESSAGE = 5000


class InvalidText(ValueError):
    """Carries a message that is safe to show to the person typing."""


def normalize_name(value) -> str:
    text = ("" if value is None else str(value)).strip()
    if len(text) > MAX_NAME:
        raise InvalidText(f"Please keep the name under {MAX_NAME} characters.")
    text = unicodedata.normalize("NFKC", text).casefold()
    text = unicodedata.normalize("NFKC", text)
    key = "".join(c for c in text if unicodedata.category(c)[0] in "LM")
    if not any(unicodedata.category(c)[0] == "L" for c in key):
        raise InvalidText("Please type the name using letters.")
    return key


def _strip_unsafe(text: str, keep: str = "") -> str:
    # Control characters and lone surrogates cannot be stored in PostgreSQL text.
    return "".join(c for c in text if c in keep or unicodedata.category(c) not in ("Cc", "Cs"))


def clean_display_name(value) -> str:
    """The admin's exact spelling, trimmed. Must be one word."""
    if not isinstance(value, str):
        raise InvalidText("Please enter a name.")
    text = value.strip()
    if len(text.split()) > 1:
        raise InvalidText("Please use a single word, with no spaces.")
    return _strip_unsafe(text)


def clean_message(value) -> str:
    if not isinstance(value, str):
        raise InvalidText("Please write a personal message.")
    text = _strip_unsafe(value.replace("\r\n", "\n").replace("\r", "\n"), keep="\n\t").strip()
    if not text:
        raise InvalidText("Please write a personal message.")
    if len(text) > MAX_MESSAGE:
        raise InvalidText(f"Please keep the message under {MAX_MESSAGE} characters.")
    return text
