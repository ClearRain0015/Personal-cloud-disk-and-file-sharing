import hashlib
import json
import re
from collections import Counter
from datetime import date
from functools import lru_cache
from pathlib import PurePath

import ahocorasick
from django.conf import settings
from django.core.exceptions import ValidationError

from .models import Rule, State, normalize


EXECUTABLE = "application/vnd.microsoft.portable-executable"
ARCHIVE = "application/zip"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ORDER = [State.CLEAN, State.WARN, State.PRIVATE, State.BLOCK]
PATTERNS = {
    "phone": re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    "email": re.compile(r"[\w.+-]{1,64}@[\w.-]{1,180}\.[a-z]{2,24}\b"),
    "credential": re.compile(r"\b(?:password|passwd|api[_-]?key|access[_-]?token|secret[_-]?key)\s*[:=]\s*\S{6,}"),
    "private_key": re.compile(r"-----begin [a-z0-9 ]{0,40}private key-----"),
}


def valid_id(value):
    try:
        date.fromisoformat(f"{value[6:10]}-{value[10:12]}-{value[12:14]}")
    except ValueError:
        return False
    weights = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
    checksum = sum(int(digit) * weight for digit, weight in zip(value[:-1], weights, strict=True))
    return "10x98765432"[checksum % 11] == value[-1]


def valid_card(value):
    digits = [int(digit) for digit in reversed(value)]
    total = sum(digits[::2]) + sum(2 * d - 9 if d >= 5 else 2 * d for d in digits[1::2])
    return len(set(value)) > 1 and total % 10 == 0


def current():
    rules = Rule.objects.filter(enabled=True).order_by("pk").values_list("pk", "kind", "value", "action")
    return compile_policy(tuple(rules), settings.CLAMD_SOCKET, settings.CONTENT_OCR, settings.OCR_LANG)


@lru_cache(maxsize=4)
def compile_policy(rules, socket_path, ocr, language):
    return Policy(rules, socket_path, ocr, language)


class Policy:
    def __init__(self, rules, socket_path, ocr, language):
        version = json.dumps([1, rules, socket_path, ocr, language])
        self.version = hashlib.sha256(version.encode()).hexdigest()
        self.hashes = set()
        self.types = {}
        self.keywords = ahocorasick.Automaton()
        self.exceptions = ahocorasick.Automaton()
        for pk, kind, raw, action in rules:
            value = normalize(raw).strip()
            if not value:
                continue
            if kind == Rule.Kind.HASH:
                self.hashes.add(value)
            elif kind == Rule.Kind.TYPE:
                self.types[value] = action
            elif kind == Rule.Kind.EXCEPTION:
                self.exceptions.add_word(value, len(value))
            else:
                self.keywords.add_word(value, (len(value), pk, action))
        for matcher in (self.keywords, self.exceptions):
            if len(matcher):
                matcher.make_automaton()

    def inspect(self, text, *, name=False):
        text = normalize(text)
        hits = Counter()
        actions = [State.CLEAN]
        if name:
            suffix = PurePath(text).suffix
            if suffix in self.types:
                actions.append(self.types[suffix])
                hits["extension"] += 1
            if suffix == ".exe":
                hits["executable"] += 1
                actions.append(State.WARN)
            if text.endswith((".env", ".pem", ".key", ".sql", "settings.py", "wp-config.php")):
                hits["configuration"] += 1
                actions.append(State.PRIVATE)
        if len(self.keywords):
            # Exceptions suppress only keyword hits fully contained in that phrase.
            spans = {}
            if len(self.exceptions):
                for end, length in self.exceptions.iter(text):
                    spans[end] = max(spans.get(end, 0), length)
            matches = 0
            for end, (length, pk, action) in self.keywords.iter(text):
                if spans and any(spans.get(i, 0) >= length + i - end for i in range(end, end + 180)):
                    continue
                hits[f"rule_{pk}"] += 1
                actions.append(action)
                matches += 1
                if matches >= 10000:
                    actions.append(State.BLOCK)
                    break
        for key, pattern in PATTERNS.items():
            count = sum(1 for _ in pattern.finditer(text))
            if count:
                hits[key] = count
                actions.append(State.PRIVATE)
        for key, pattern, valid in [
            ("identity", r"(?<!\d)[1-9][0-9]{16}[0-9x](?!\d)", valid_id),
            ("bank_card", r"(?<!\d)[0-9]{16,19}(?!\d)", valid_card),
        ]:
            count = sum(valid(m.group()) for m in re.finditer(pattern, text))
            if count:
                hits[key] = count
                actions.append(State.PRIVATE)
        return max(actions, key=ORDER.index), dict(hits)

    def check_name(self, name):
        state, _ = self.inspect(name, name=True)
        if state == State.BLOCK:
            raise ValidationError("名称触发禁用规则，请修改后重试。")
