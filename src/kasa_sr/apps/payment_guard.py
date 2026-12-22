"""Payment check: before you press Send, Pay or Confirm, hear what you are about to send, and to whom.

Mobile money (MTN MoMo, Telecel Cash, AT Money), bank transfers and bill payments ask for an amount and a
phone or account number on one screen, then a button. A misheard digit sends money to a stranger. When focus
reaches such a button, Kasa reads the amount in words and the number in small groups, names the network the
number usually belongs to, and warns about what looks wrong. Kasa only reads: it never presses, types or
changes anything, and it never reads PIN or password boxes.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Sequence, Tuple

# Words on the button that sends money. Matched as whole words in its name.
_PAY_WORDS = ("send", "pay", "confirm", "transfer", "withdraw", "proceed", "continue", "submit", "buy",
              "purchase", "approve", "authorise", "authorize", "complete", "checkout")
_MONEY_PAGE_WORDS = ("momo", "mobile money", "telecel cash", "at money", "airteltigo money", "wallet",
                     "transfer", "send money", "payment", "pay ", "withdraw", "cash out", "airtime", "bundle",
                     "recipient", "beneficiary", "amount", "ghs", "gh₵", "cedi", "bank", "account number")
_AMOUNT_LABELS = ("amount", "how much", "value", "total", "price", "sum", "ghs", "gh₵", "cedi")
_NUMBER_LABELS = ("phone", "mobile", "number", "recipient", "receiver", "beneficiary", "wallet", "account",
                  "momo", "msisdn", "to")
_SECRET_LABELS = ("pin", "password", "passcode", "otp", "code", "cvv", "secret")

# Ghana mobile network codes (National Communications Authority numbering). People can keep their number
# when they change network, so the network is only "usually" right.
_NETWORKS = {
    "024": "MTN", "025": "MTN", "053": "MTN", "054": "MTN", "055": "MTN", "059": "MTN",
    "020": "Telecel", "050": "Telecel",
    "026": "AT", "027": "AT", "056": "AT", "057": "AT",
    "023": "Glo",
}


@dataclass
class Field:
    label: str
    value: str
    protected: bool = False


@dataclass
class PaymentCheck:
    amount: Optional[str] = None       # spoken amount ("one hundred and fifty Ghana cedis")
    number: Optional[str] = None       # spoken number in groups
    network: Optional[str] = None
    warnings: List[str] = field(default_factory=list)

    def speech(self) -> str:
        parts = []
        if self.amount:
            parts.append(f"Amount {self.amount}")
        if self.number:
            parts.append(f"to {self.number}" + (f", usually {self.network}" if self.network else ""))
        text = "Check: " + ", ".join(parts) + "." if parts else ""
        if self.warnings:
            text += " " + " ".join(self.warnings)
        return text.strip()


def is_pay_button(name: str) -> bool:
    words = set(re.findall(r"[a-z]+", (name or "").casefold()))
    return any(w in words for w in _PAY_WORDS)


def looks_like_money_screen(texts: Iterable[str]) -> bool:
    """A window or page about sending money (its title or field labels say so)."""
    joined = " ".join(t.casefold() for t in texts if t) + " "
    return any(word in joined for word in _MONEY_PAGE_WORDS)


def _has(label: str, words: Sequence[str]) -> bool:
    low = f" {(label or '').casefold()} "
    return any(re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", low) for w in words)


def network_of(digits: str) -> Optional[str]:
    local = local_number(digits)
    return _NETWORKS.get(local[:3]) if local else None


def local_number(text: str) -> Optional[str]:
    """A Ghana mobile number as ten local digits (0241234567), from 0241234567, +233 24 123 4567 or 233241234567."""
    digits = re.sub(r"\D", "", text or "")
    if digits.startswith("233") and len(digits) == 12:
        digits = "0" + digits[3:]
    elif len(digits) == 9 and not digits.startswith("0"):
        digits = "0" + digits
    return digits if len(digits) == 10 and digits.startswith("0") else None


def spoken_groups(digits: str) -> str:
    """0241234567 -> "0 2 4, 1 2 3, 4 5 6 7": easy to compare with what you were told."""
    d = re.sub(r"\D", "", digits or "")
    if len(d) == 10:
        groups = [d[:3], d[3:6], d[6:]]
    else:
        groups = [d[i:i + 4] for i in range(0, len(d), 4)]
    return ", ".join(" ".join(g) for g in groups if g)


def check_payment(fields: Sequence[Field]) -> Optional[PaymentCheck]:
    """What the screen is about to send. None when there is nothing to check (no amount and no number)."""
    from ..speech.amount_verify import verify_amount
    result = PaymentCheck()
    amount_field = number_field = None
    for f in fields:
        if f.protected or _has(f.label, _SECRET_LABELS) or not (f.value or "").strip():
            continue  # never read PINs, passwords or codes
        if amount_field is None and _has(f.label, _AMOUNT_LABELS):
            amount_field = f
        elif number_field is None and _has(f.label, _NUMBER_LABELS) and re.search(r"\d{6,}", re.sub(r"[\s+-]", "", f.value)):
            number_field = f
    if amount_field is None and number_field is None:
        return None
    if amount_field is not None:
        reading = verify_amount(amount_field.value)
        result.amount = reading.words if getattr(reading, "words", None) else amount_field.value
        result.warnings += [w[:1].upper() + w[1:].rstrip(".") + "." for w in getattr(reading, "warnings", []) if w]
    if number_field is not None:
        raw = number_field.value
        local = local_number(raw)
        digits = re.sub(r"\D", "", raw)
        result.number = spoken_groups(local or digits)
        if local:
            result.network = network_of(local)
            if result.network is None:
                result.warnings.append("This does not look like a Ghana mobile network code.")
        elif _has(number_field.label, ("phone", "mobile", "momo", "wallet", "msisdn")):
            result.warnings.append(f"The number has {len(digits)} digits; a Ghana mobile number has 10.")
    return result


def fields_from_pairs(pairs: Iterable[Tuple[str, str, bool]]) -> List[Field]:
    return [Field(label or "", value or "", bool(protected)) for label, value, protected in pairs]
