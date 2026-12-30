"""Base58, the notation of addresses on the XRP Ledger and Solana."""

from __future__ import annotations


def decode(text: str, alphabet: str) -> bytes | None:
    """Return what the text stands for, or None if a character is not allowed."""
    number = 0
    for char in text:
        if (digit := alphabet.find(char)) < 0:
            return None
        number = number * 58 + digit
    zeros = len(text) - len(text.lstrip(alphabet[0]))
    return bytes(zeros) + number.to_bytes((number.bit_length() + 7) // 8)


def encode(data: bytes, alphabet: str) -> str:
    """Return the text for the data."""
    number = int.from_bytes(data)
    text = ""
    while number:
        number, digit = divmod(number, 58)
        text = alphabet[digit] + text
    return alphabet[0] * (len(data) - len(data.lstrip(b"\0"))) + text
