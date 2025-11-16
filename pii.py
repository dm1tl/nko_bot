import re

# ================== БАЗОВЫЕ РЕГУЛЯРКИ ==================

# Телефоны: российские +7 / 8 и более общие международные
PHONE_REGEX = re.compile(
    r"""
    (?:
        (\+7|8|\+?\d{1,3})        # код страны (Россия / международный)
        [\s\-().]*               
    )?
    (?:\d{3}[\s\-().]*){2}\d{2}[\s\-().]*\d{2}
    """,
    re.VERBOSE,
)

# Email
EMAIL_REGEX = re.compile(
    r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b'
)

# Карты: 13–19 цифр (с пробелами/дефисами)
CARD_REGEX = re.compile(
    r'\b(?:\d[ -]?){13,19}\b'
)

# Паспорт РФ: "12 34 567890" или "1234 567890"
PASSPORT_REGEX = re.compile(
    r'\b\d{2}\s?\d{2}\s?\d{6}\b'
)

# СНИЛС: "123-456-789 00"
SNILS_REGEX = re.compile(
    r'\b\d{3}-\d{3}-\d{3}\s?\d{2}\b'
)

# ИНН: 10 или 12 цифр, иногда с триггером "ИНН"
INN_REGEX = re.compile(
    r'(?i)\bИНН\b[:\s\-]*\d{10}(\d{2})?\b|\b\d{10}(\d{2})?\b'
)

# Простейший адрес: "ул. Ленина, д. 5", "улица Пушкина, дом 10"
ADDRESS_REGEX = re.compile(
    r'(?i)\b(ул\.?|улица|проспект|пр-кт|пр-т|пр\.?|переулок|пер\.?|шоссе|ш\.)\b[^,\n]{0,60}'
)

# Русские ФИО: Имя Фамилия / Имя Отчество Фамилия
RUSSIAN_FIO_REGEX = re.compile(
    r'\b[А-ЯЁ][а-яё]+(?:\s+[А-ЯЁ][а-яё]+){1,2}\b'
)

# Латинские ФИО: John Smith / John Ronald Reuel Tolkien
LATIN_FIO_REGEX = re.compile(
    r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3}\b'
)

# Длинные цифровые хвосты: любые 9+ подряд идущих цифр
LONG_DIGIT_REGEX = re.compile(
    r'\b\d{9,}\b'
)

# ================== ТРИГГЕРНЫЕ СЛОВА ==================

TRIGGER_PATTERNS = [
    # телефон / мобила
    re.compile(
        r'(?i)\b(телефон|номер телефона|моб\.?|мобильный|phone|mobile)\b[:\s\-–]*([^\s,;]{3,40})'
    ),
    # почта / email
    re.compile(
        r'(?i)\b(почта|email|e-mail)\b[:\s\-–]*([^\s,;]{3,60})'
    ),
    # логин / пользователь
    re.compile(
        r'(?i)\b(логин|login|пользователь|user|username)\b[:\s\-–]*([^\s,;]{3,60})'
    ),
    # пароль
    re.compile(
        r'(?i)\b(пароль|password|pass)\b[:\s\-–]*([^\s,;]{3,60})'
    ),
    # коды из смс
    re.compile(
        r'(?i)\b(код из смс|смс-код|sms-код|код подтверждения|one-time code|otp)\b[:\s\-–]*([^\s,;]{2,20})'
    ),
    # номер карты / счёта
    re.compile(
        r'(?i)\b(номер карты|карта|card|сч[её]т|account|iban)\b[:\s\-–]*([^\s,;]{3,60})'
    ),
]


def _mask_triggers(text: str) -> str:
    """
    Маскирует значения, которые следуют за триггерными словами:
    "телефон", "почта", "логин", "пароль", "код из смс", "номер карты" и т.п.

    Пример:
      "телефон: +7 999 123-45-67" -> "телефон: [SENSITIVE]"
    """

    masked = text

    for pattern in TRIGGER_PATTERNS:
        def repl(m):
            trigger = m.group(1)
            return f"{trigger}: [SENSITIVE]"
        masked = pattern.sub(repl, masked)

    return masked


def mask_pii(text: str) -> str:
    """
    Маскирование персональных данных (ПДн) в произвольном тексте.

    Что маскируем:
      • телефоны        → [PHONE]
      • email           → [EMAIL]
      • номера карт     → [CARD]
      • паспорт РФ      → [PASSPORT]
      • СНИЛС           → [SNILS]
      • ИНН             → [INN]
      • адреса          → [ADDRESS]
      • русские ФИО     → [FIO]
      • латинские ФИО   → [FIO]
      • любые длинные числа (ID/счета/договора) → [ID]
      • любые данные, стоящие после триггерных слов
        (телефон, почта, логин, пароль, код из смс, номер карты) → [SENSITIVE]

    Функция не идеальна, но даёт хорошее базовое обезличивание
    без зависимости от внешних сервисов.
    """

    if not text:
        return text

    masked = text

    # 1. Структурированные сущности
    masked = EMAIL_REGEX.sub("[EMAIL]", masked)
    masked = PHONE_REGEX.sub("[PHONE]", masked)
    masked = CARD_REGEX.sub("[CARD]", masked)
    masked = PASSPORT_REGEX.sub("[PASSPORT]", masked)
    masked = SNILS_REGEX.sub("[SNILS]", masked)
    masked = INN_REGEX.sub("[INN]", masked)
    masked = ADDRESS_REGEX.sub("[ADDRESS]", masked)

    # 2. ФИО (русские и латинские)
    masked = RUSSIAN_FIO_REGEX.sub("[FIO]", masked)
    masked = LATIN_FIO_REGEX.sub("[FIO]", masked)

    # 3. Длинные числовые хвосты (ID/счета/договора)
    masked = LONG_DIGIT_REGEX.sub("[ID]", masked)

    # 4. Триггерные слова: телефон, почта, логин, пароль, код и т.п.
    masked = _mask_triggers(masked)

    return masked
