"""Mask recognizable personal identifiers before sending text to a model."""

import re


IDENTIFIERS = (
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[이메일]"),
    (re.compile(r"(?<!\d)\d{6}[ \t.-]*[1-8]\d{6}(?!\d)"), "[주민등록번호]"),
    (
        re.compile(r"(?<!\d)(?:\+82[ \t.-]*\(?0?\d{1,2}\)?|\(?0\d{1,2}\)?)[ \t.-]*\d{3,4}[ \t.-]*\d{4}(?!\d)"),
        "[전화번호]",
    ),
    (
        re.compile(
            r"((?:성명|이름)[ \t]*(?::|：|은|는|이)[ \t]*)"
            r"([가-힣]{2,6}?)(?=입니다|이에요|예요|이라고|이고|이며|[\s,.;!?(]|$)"
        ),
        r"\1[이름]",
    ),
    (
        re.compile(r"((?:성명|이름)[ \t]*[:：][ \t]*)[A-Za-z]+(?:[ \t]+[A-Za-z]+)*"),
        r"\1[이름]",
    ),
    (
        re.compile(r"([가-힣A-Za-z0-9·]+(?:로|길)[ \t]+)\d+(?:-\d+)?(?:[ \t]+\d+(?:동|호))*"),
        r"\1[상세 주소]",
    ),
)


def redact_identifiers(text: str) -> str:
    for pattern, replacement in IDENTIFIERS:
        text = pattern.sub(replacement, text)
    return text
