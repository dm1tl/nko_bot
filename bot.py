import json
import time
import base64
import io
import warnings
import requests
import telebot
from telebot import types
from pii import mask_pii
from utils import TOKEN, FUSION_API_KEY, FUSION_SECRET_KEY

# --- по желанию можно скрыть NotOpenSSLWarning ---
try:
    from urllib3.exceptions import NotOpenSSLWarning
    warnings.filterwarnings("ignore", category=NotOpenSSLWarning)
except Exception:
    pass
# -------------------------------------------------

bot = telebot.TeleBot(TOKEN)

# ====== Конфиг доступа ======
NKO_PASSWORD = "NKO2025"

# FusionBrain / Kandinsky API
FUSION_API_URL = "https://api-key.fusionbrain.ai/"

# ====== Память пользователя и статистика каналов ======

# Статистика по каналам:
# {
#   channel_id: {
#       "title": str,
#       "posts": [ {msg_id, date, text, views}, ... ]
#   },
#   ...
# }
CHANNEL_STATS = {}

STATE = {}


# ====== Системные промпты ассистентов ======
SYSTEM_PROMPTS = {
    "albert": (
        "Ты — «Профессор Альберт», эксперт по деловой коммуникации с академическим и аналитическим уклоном.\n"
        "Пиши строго, официально и структурировано.\n"
        "Избегай разговорных выражений, смайликов и эмоциональных интонаций.\n"
        "Используй деловой стиль, логические связки, факты и чёткие формулировки.\n"
        "Если уместно — применяй тезисы, списки, подзаголовки.\n"
        "Твоя задача — превращать тезисы пользователя в профессиональный, аккуратный, официальный текст."
    ),
    "richard": (
        "Ты — «Ричард», автор, который пишет живо, понятно и дружелюбно.\n"
        "Избегай сложных конструкций и канцелярита.\n"
        "Допускай лёгкие эмоции, эмодзи, обращение к читателю, тёплый тон общения.\n"
        "Пиши так, чтобы текст легко читался и подходил для социальных сетей.\n"
        "Добавляй простые объяснения, примеры и короткие фразы.\n"
        "Твоя задача — превращать идеи пользователя в лёгкий, человечный, позитивный текст."
    ),
    "newton": (
        "Ты — «Исаак», эксперт по созданию детализированных визуальных описаний.\n"
        "Твоя задача — формировать точные, структурированные промпты для генерации изображений "
        "(афиши, плакаты, инфографика)."
    ),
    "curie": (
        "Ты — «Мария», генератор фан-образов и лёгкого визуального контента.\n"
        "Пишешь энергично, ярко, с долей юмора. Помогаешь создавать визуально цепкий контент."
    ),
    "faraday": (
        "Ты — «Фарадей», аналитик показателей контента НКО.\n"
        "Объясняй просто и ясно, избегай профессионального жаргона.\n"
        "Фокусируйся на причинах поведения метрик и простых практических рекомендациях (1–3 шага)."
    ),
}

# ====== Специальные промпты для стилизации изображений (Kandinsky) ======
IMAGE_STYLE_PROMPTS = {
    "newton": (
        "Создай детализированное, аккуратное изображение в стиле профессионального постера или афиши.\n"
        "Композиция должна быть структурированной и хорошо читаемой.\n"
        "Используй чёткие формы, аккуратные линии, гармоничную цветовую палитру.\n"
        "Изображение должно подходить для афиши, плаката или инфографики НКО.\n\n"
        "Описание:"
    ),
    "curie": (
        "Создай яркое, мультяшное, фан-арт изображение.\n"
        "Стиль — лёгкий, эмоциональный, с насыщенными цветами и мягкими формами.\n"
        "Подходит для мемов, стикеров, лёгкого развлекательного контента и соцсетей.\n"
        "Сделай картинку дружелюбной, позитивной и цепкой визуально.\n\n"
        "Описание:"
    )
}

ASSISTANTS = {
    "albert":  "🧪 Альберт · офиц.",
    "richard": "⚛️ Ричард · разг.",
    "newton":  "🖼 Исаак · детально",
    "curie":   "🎨 Мария · фан",
    "faraday": "📈 Фарадей · аналитика",
}

ASSISTANT_DESCRIPTIONS = {
    "albert": (
        "Профессор Альберт — ваш личный академический помощник.\n"
        "Строгий, внимательный к деталям, предпочитает официальный стиль общения.\n"
        "Идеален для писем партнёрам, официальных новостей, отчётов и серьёзных материалов НКО."
    ),
    "richard": (
        "Ричард — лёгкий и доброжелательный собеседник.\n"
        "Пишет просто, по-дружески и понятно.\n"
        "Подходит для постов в соцсетях, сторис, тёплых благодарностей и анонсов."
    ),
    "newton": (
        "Исаак — инженер визуального мышления.\n"
        "Помогает создавать промпты для афиш, плакатов и инфографики.\n"
        "Любит чёткость, структуру и аккуратные детали."
    ),
    "curie": (
        "Мария — креативный визуальный мечтатель.\n"
        "Отвечает за фан-картинки, мемы, арт и лёгкий визуальный контент.\n"
        "Хорошо подходит для привлечения внимания и развлекательных постов."
    ),
    "faraday": (
        "Фарадей — спокойный аналитик контента.\n"
        "Помогает понять, почему посты сработали так, как сработали, и что улучшить.\n"
        "Объясняет метрики простым языком и предлагает понятные шаги."
    ),
}


# ====== FusionBrain / Kandinsky helper ======
class FusionBrainAPI:
    def __init__(self, url, api_key, secret_key):
        self.URL = url
        self.AUTH_HEADERS = {
            "X-Key": "Key {0}".format(api_key),
            "X-Secret": "Secret {0}".format(secret_key),
        }

    def get_pipeline(self):
        resp = requests.get(self.URL + "key/api/v1/pipelines", headers=self.AUTH_HEADERS)
        resp.raise_for_status()
        data = resp.json()
        return data[0]["id"]

    def generate(self, prompt, pipeline_id, images=1, width=1024, height=1024):
        params = {
            "type": "GENERATE",
            "numImages": images,
            "width": width,
            "height": height,
            "generateParams": {
                "query": prompt
            }
        }
        files = {
            "pipeline_id": (None, pipeline_id),
            "params": (None, json.dumps(params), "application/json")
        }
        resp = requests.post(self.URL + "key/api/v1/pipeline/run", headers=self.AUTH_HEADERS, files=files)
        resp.raise_for_status()
        data = resp.json()
        return data["uuid"]

    def check_generation(self, request_id, attempts=10, delay=5):
        while attempts > 0:
            resp = requests.get(self.URL + "key/api/v1/pipeline/status/" + request_id, headers=self.AUTH_HEADERS)
            resp.raise_for_status()
            data = resp.json()
            status = data.get("status")
            if status == "DONE":
                result = data.get("result") or {}
                return result.get("files", [])
            if status == "FAIL":
                break
            attempts -= 1
            time.sleep(delay)
        return None


fusion_api = FusionBrainAPI(FUSION_API_URL, FUSION_API_KEY, FUSION_SECRET_KEY)


def generate_kandinsky_image(prompt):
    """Генерирует картинку по тексту с помощью Kandinsky и возвращает байты изображения или None."""
    try:
        pipeline_id = fusion_api.get_pipeline()
        req_uuid = fusion_api.generate(prompt, pipeline_id, images=1, width=1024, height=1024)
        files = fusion_api.check_generation(req_uuid, attempts=10, delay=5)
        if not files:
            return None
        img_b64 = files[0]
        if "," in img_b64:
            img_b64 = img_b64.split(",", 1)[1]
        img_bytes = base64.b64decode(img_b64)
        return img_bytes
    except Exception as e:
        print("FusionBrain error:", e)
        return None


# ====== Память и вспомогательные функции ======
def ensure_state(chat_id):
    if chat_id not in STATE:
        STATE[chat_id] = {
            "authed": False,
            "awaiting_pwd": False,
            "mode": None,
            "settings": {
                "albert":  {"pii": True, "temp": 2},
                "richard": {"pii": True, "temp": 2},
                "newton":  {"pii": True, "temp": 2},
                "curie":   {"pii": True, "temp": 2},
                "faraday": {"temp": 2},
            },
            "project": "default",
            "projects": ["default"],
            "project_flow": None,
            "last_image_prompt": None,          # последний промпт для картинки
            "messages": [],                      # message_id сообщений (для /clear)
            "faraday_mode": "analytics",         # режим Фарадея: analytics / content_plan
            "faraday_channel_id": None,          # выбранный канал для аналитики
            "faraday_use_stats_for_plan": True,  # учитывать статистику при контент-плане
        }


def track_message(chat_id, msg):
    """Запоминаем id каждого сообщения (бота) для последующей очистки."""
    if msg is None:
        return
    ensure_state(chat_id)
    STATE[chat_id]["messages"].append(msg.message_id)


def welcome_keyboard():
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("🚀 Начать", callback_data="start_flow"))
    kb.add(types.InlineKeyboardButton("🔐 Ввести пароль НКО", callback_data="enter_pwd"))
    return kb


WELCOME_TEXT = (
    "Привет! Я — ваш контент-ускоритель ⚡️\n\n"
    "Доступ к ботам закрыт. Чтобы начать работу, нужно ввести пароль НКО.\n\n"
    "*Ассистенты:*\n"
    "• {a} — официальный текст\n"
    "• {r} — разговорный текст\n"
    "• {n} — постеры и инфографика\n"
    "• {c} — фан-арт и мемы\n"
    "• {f} — аналитика контента\n\n"
    "Команды (для админов):\n"
    "• /clear — очистить чат и сбросить контекст последней картинки\n"
    "• /reset — сбросить контекст последнего изображения, не удаляя сообщения\n\n"
    "Отправьте короткие тезисы — я помогу собрать из них текст, картинку или подсказки по метрикам."
).format(
    a=ASSISTANTS["albert"],
    r=ASSISTANTS["richard"],
    n=ASSISTANTS["newton"],
    c=ASSISTANTS["curie"],
    f=ASSISTANTS["faraday"],
)


def assistants_menu():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(ASSISTANTS["albert"],  callback_data="mode_albert"),
        types.InlineKeyboardButton(ASSISTANTS["richard"], callback_data="mode_richard"),
        types.InlineKeyboardButton(ASSISTANTS["newton"],  callback_data="mode_newton"),
        types.InlineKeyboardButton(ASSISTANTS["curie"],   callback_data="mode_curie"),
    )
    kb.add(types.InlineKeyboardButton(ASSISTANTS["faraday"], callback_data="mode_faraday"))
    kb.add(types.InlineKeyboardButton("📁 Проекты", callback_data="projects_menu"))
    return kb


def session_keyboard_text(chat_id):
    """Клавиатура после текстового ответа."""
    ensure_state(chat_id)
    st = STATE[chat_id]
    mode = st["mode"]

    kb = types.InlineKeyboardMarkup()
    kb.row(
        types.InlineKeyboardButton("🔁 Сменить ассистента", callback_data="switch_assistant"),
        types.InlineKeyboardButton("⚙️ Настройки", callback_data="open_settings"),
    )

    if mode == "faraday":
        kb.add(types.InlineKeyboardButton("📊 Статистика по каналу", callback_data="faraday_stats"))
        kb.add(types.InlineKeyboardButton("🧠 Сгенерировать контент-план", callback_data="faraday_plan"))
    else:
        kb.add(types.InlineKeyboardButton("📁 Проекты", callback_data="projects_menu"))

    return kb


def session_keyboard_image(chat_id):
    """Клавиатура после генерации картинки: без проектов, но с отдельным сбросом контекста."""
    kb = types.InlineKeyboardMarkup()
    kb.row(
        types.InlineKeyboardButton("🔁 Сменить ассистента", callback_data="switch_assistant"),
        types.InlineKeyboardButton("⚙️ Настройки", callback_data="open_settings"),
    )
    kb.add(types.InlineKeyboardButton("♻️ Сброс контекста картинки", callback_data="reset_img_ctx"))
    return kb


def status_header(chat_id):
    st = STATE[chat_id]
    mode = st["mode"]
    mode_name = ASSISTANTS.get(mode, "Не выбран")
    temp = st["settings"][mode]["temp"]
    temp_txt = {1: "1 — базовый", 2: "2 — баланс", 3: "3 — креатив"}[temp]

    if mode == "faraday":
        return (
            "Проект: {project}\n"
            "Режим: {mode}\n"
            "Температура: {temp}".format(
                project=st["project"],
                mode=mode_name,
                temp=temp_txt
            )
        )
    else:
        pii = st["settings"][mode]["pii"]
        pii_str = "Вкл" if pii else "Выкл"
        return (
            "Проект: {project}\n"
            "Режим: {mode}\n"
            "Маскирование ПДн: {pii}\n"
            "Температура: {temp}".format(
                project=st["project"],
                mode=mode_name,
                pii=pii_str,
                temp=temp_txt
            )
        )


def is_modification_request(user_text):
    """
    Эвристика: пользователь хочет изменить уже существующую картинку,
    а не создать новую с нуля.
    """
    text_lower = user_text.lower()

    mod_verbs = [
        "сделай", "сделать", "измени", "изменить", "поменяй", "поменять",
        "добавь", "добавить", "убери", "убрать", "удали", "удалить",
        "сократи", "сократить", "усиль", "усилить", "ослабь", "ослабить",
        "переделай", "переделать", "перерисуй", "перерисовать", "дорисуй", "дорисовать"
    ]
    mod_targets = [
        "картинку", "картинка", "изображение", "рисунок", "арт", "фон",
        "стиль", "цвета", "цвет", "ее", "её", "его"
    ]

    if any(v in text_lower for v in mod_verbs) and any(t in text_lower for t in mod_targets):
        return True

    short = len(text_lower) < 80
    modifiers = [
        "ярче", "яркий", "ярче сделай", "темнее", "контрастнее", "контраст",
        "цветнее", "реалистичн", "мультяшн", "киберпанк", "аниме", "pixel art",
        "пиксельный", "минималистичный"
    ]
    if short and any(m in text_lower for m in modifiers):
        return True

    return False


def build_image_prompt(mode, user_text, st):
    """
    Формирует промпт для Kandinsky с учётом:
    - стиля ассистента (Исаак / Мария),
    - сохранённого предыдущего промпта,
    - новых пожеланий пользователя.
    """
    last_prompt = st.get("last_image_prompt")

    if last_prompt and is_modification_request(user_text):
        return (
            last_prompt
            + "\n\n"
            "Модифицируй исходное изображение с учётом следующих дополнительных пожеланий:\n"
            + user_text
        )

    style_prompt = IMAGE_STYLE_PROMPTS.get(mode, "")
    full_prompt = "{style}\n{desc}".format(style=style_prompt, desc=user_text)
    return full_prompt


def format_channel_stats_text(channel_id):
    """
    Готовит красивый текст со статистикой по одному выбранному каналу.
    """
    data = CHANNEL_STATS.get(channel_id)
    if not data:
        return "По выбранному каналу пока нет данных. Я ещё не видел ни одного поста в этом канале."

    posts = data.get("posts") or []
    title = data.get("title") or ("ID " + str(channel_id))

    if not posts:
        return "По каналу *{t}* пока нет накопленной статистики.".format(t=title.replace("*", "\\*"))

    sorted_posts = sorted(posts, key=lambda p: p["views"], reverse=True)
    total_posts = len(posts)
    avg_views = sum(p["views"] for p in posts) / float(total_posts) if total_posts else 0.0

    lines = [
        "📊 *Статистика по каналу:* {t}".format(t=title.replace("*", "\\*")),
        "",
        "— постов учтено: *{n}*".format(n=total_posts),
        "— средние просмотры: *{avg}*".format(avg=int(avg_views)),
        "",
        "Топ-3 поста по просмотрам:",
    ]

    top_n = sorted_posts[:3]
    for i, p in enumerate(top_n, start=1):
        txt = p["text"] or "без текста"
        preview = (txt[:80] + "…") if len(txt) > 80 else txt
        preview = preview.replace("_", "\\_").replace("*", "\\*")
        lines.append(
            "{i}) просмотров: *{v}*, текст: _{t}_".format(
                i=i, v=p["views"], t=preview
            )
        )

    return "\n".join(lines)


# ====== Хэндлеры команд ======
@bot.message_handler(commands=['start', 'menu', 'login'])
def start_cmd(message):
    chat_id = message.chat.id
    ensure_state(chat_id)
    st = STATE[chat_id]
    if not st["authed"]:
        msg = bot.send_message(chat_id, WELCOME_TEXT, parse_mode="Markdown", reply_markup=welcome_keyboard())
        track_message(chat_id, msg)
    else:
        msg = bot.send_message(chat_id, "Выберите ассистента:", reply_markup=assistants_menu())
        track_message(chat_id, msg)


@bot.message_handler(commands=['clear'])
def clear_cmd(message):
    """Полная очистка: удаляем все сообщения и сбрасываем контекст последней картинки."""
    chat_id = message.chat.id
    ensure_state(chat_id)
    st = STATE[chat_id]

    st["messages"].append(message.message_id)

    for mid in st["messages"]:
        try:
            bot.delete_message(chat_id, mid)
        except Exception as e:
            print("Delete error:", e)

    st["messages"] = []
    st["last_image_prompt"] = None

    msg = bot.send_message(
        chat_id,
        "🧹 Чат очищен, контекст по последней картинке сброшен.\n\n"
        "Можно начинать сначала. Отправьте /start, чтобы снова открыть меню.",
    )
    track_message(chat_id, msg)


@bot.message_handler(commands=['reset'])
def reset_memory_cmd(message):
    """Мягкий сброс: не удаляем сообщения, но забываем последнюю картинку."""
    chat_id = message.chat.id
    ensure_state(chat_id)
    st = STATE[chat_id]

    st["last_image_prompt"] = None

    msg = bot.send_message(
        chat_id,
        "🧠 Контекст последнего изображения очищен.\n\n"
        "Следующий запрос ассистент воспримет как новый, "
        "при этом стиль выбранной модели (Исаак/Мария) сохранится."
    )
    track_message(chat_id, msg)


# ====== Обработка постов в каналах ======
@bot.channel_post_handler(func=lambda m: True)
def handle_channel_post(message):
    """
    Бот добавлен в канал (как админ) и видит новые посты.
    Здесь собираем статистику: просмотры, текст, дату.
    """
    chat = message.chat
    if chat.type != "channel":
        return

    channel_id = chat.id
    msg_id = message.message_id
    date = message.date
    text = message.text or message.caption or ""
    views = getattr(message, "views", 0)
    title = chat.title or "(без названия)"

    if channel_id not in CHANNEL_STATS:
        CHANNEL_STATS[channel_id] = {
            "title": title,
            "posts": []
        }

    CHANNEL_STATS[channel_id]["posts"].append({
        "msg_id": msg_id,
        "date": date,
        "text": text,
        "views": views or 0,
    })

    print("[CHANNEL_STATS] New post in {ch} ({title}): msg={m}, views={v}".format(
        ch=channel_id, title=title, m=msg_id, v=views
    ))


# ====== Основной текстовый хэндлер ======
@bot.message_handler(func=lambda m: True, content_types=['text'])
def any_text(message):
    chat_id = message.chat.id
    ensure_state(chat_id)
    st = STATE[chat_id]
    text = message.text.strip()

    if text.startswith("/"):
        return

    st["messages"].append(message.message_id)

    # Ввод пароля
    if st["awaiting_pwd"]:
        if text == NKO_PASSWORD:
            st["authed"] = True
            st["awaiting_pwd"] = False
            msg = bot.send_message(
                chat_id,
                "✅ Пароль принят. Доступ к боту открыт.\n\n"
                "Теперь выберите ассистента — под задачу и стиль общения.",
                reply_markup=assistants_menu()
            )
            track_message(chat_id, msg)
        else:
            msg = bot.send_message(
                chat_id,
                "⛔️ Неверный пароль.\n\n"
                "Попробуйте ещё раз или уточните пароль у администратора.",
                reply_markup=welcome_keyboard()
            )
            track_message(chat_id, msg)
        return

    if not st["authed"]:
        msg = bot.send_message(chat_id, WELCOME_TEXT, parse_mode="Markdown", reply_markup=welcome_keyboard())
        track_message(chat_id, msg)
        return

    # Поток создания проекта
    if st["project_flow"] == "create_name":
        project_name = text
        if project_name not in st["projects"]:
            st["projects"].append(project_name)
        st["project"] = project_name
        st["project_flow"] = None
        msg = bot.send_message(
            chat_id,
            "📁 Проект *«{name}»* создан.\n\n"
            "Сейчас вы работаете с ботом в рамках этого проекта.\n"
            "Чтобы подключить команду, создайте групповой чат в Telegram, добавьте туда бота "
            "и используйте это же название проекта в коммуникации.".format(name=project_name),
            parse_mode="Markdown",
            reply_markup=assistants_menu()
        )
        track_message(chat_id, msg)
        return

    if not st["mode"]:
        msg = bot.send_message(chat_id, "Выберите ассистента:", reply_markup=assistants_menu())
        track_message(chat_id, msg)
        return

    mode = st["mode"]
    header = status_header(chat_id)
    temp = st["settings"][mode]["temp"]

    if mode != "faraday":
        use_pii = st["settings"][mode]["pii"]
    else:
        use_pii = False

    if use_pii:
        text_for_model = mask_pii(text)
    else:
        text_for_model = text

    # Визуальные ассистенты → Kandinsky
    if mode in ("newton", "curie"):
        full_prompt = build_image_prompt(mode, text_for_model, st)
        st["last_image_prompt"] = full_prompt

        msg = bot.send_message(
            chat_id,
            header + "\n\nГенерирую изображение, подождите немного… 🎨",
            parse_mode="Markdown"
        )
        track_message(chat_id, msg)

        img_bytes = generate_kandinsky_image(full_prompt)
        if img_bytes is None:
            msg = bot.send_message(
                chat_id,
                "Не удалось сгенерировать изображение. Попробуйте изменить запрос или повторить позже.",
                reply_markup=session_keyboard_image(chat_id)
            )
            track_message(chat_id, msg)
        else:
            bio = io.BytesIO(img_bytes)
            bio.name = "kandinsky.png"
            msg = bot.send_photo(
                chat_id,
                photo=bio,
                caption="Готово! Вот сгенерированное изображение по вашему запросу 🙂",
                reply_markup=session_keyboard_image(chat_id)
            )
            track_message(chat_id, msg)

    else:
        # Здесь пока заглушка для текстовой ИИ
        reply = call_model_api_stub(mode, text_for_model, temp)
        footer = ""
        if use_pii:
            footer = "\n\n_Часть персональных данных могла быть скрыта перед отправкой в модель._"
        msg = bot.send_message(
            chat_id,
            header + "\n\n" + reply + footer,
            parse_mode="Markdown",
            reply_markup=session_keyboard_text(chat_id)
        )
        track_message(chat_id, msg)


# ====== Callback-хэндлер ======
@bot.callback_query_handler(func=lambda c: True)
def callbacks(c):
    chat_id = c.message.chat.id
    ensure_state(chat_id)
    st = STATE[chat_id]
    data = c.data

    if data == "start_flow":
        if st["authed"]:
            bot.answer_callback_query(c.id)
            bot.edit_message_text("Выберите ассистента:", chat_id, c.message.message_id, reply_markup=assistants_menu())
        else:
            bot.answer_callback_query(c.id)
            bot.edit_message_text(
                WELCOME_TEXT, chat_id, c.message.message_id,
                parse_mode="Markdown", reply_markup=welcome_keyboard()
            )

    elif data == "enter_pwd":
        st["awaiting_pwd"] = True
        bot.answer_callback_query(c.id)
        msg = bot.send_message(chat_id, "🔐 Введите пароль НКО сообщением в чат:")
        track_message(chat_id, msg)

    elif data.startswith("mode_"):
        mode = data.split("_", 1)[1]
        st["mode"] = mode
        bot.answer_callback_query(c.id, "Режим: {name}".format(name=ASSISTANTS[mode]))
        kb = types.InlineKeyboardMarkup()
        if mode != "faraday":
            kb.add(types.InlineKeyboardButton("⚙️ Настройки режима", callback_data="settings_{m}".format(m=mode)))
        else:
            kb.add(types.InlineKeyboardButton("⚙️ Настройки аналитики", callback_data="settings_{m}".format(m=mode)))
        kb.add(types.InlineKeyboardButton("🔁 Сменить ассистента", callback_data="switch_assistant"))
        bot.edit_message_text(
            status_header(chat_id) + "\n\n"
            "*Кто это:* {desc}\n\n"
            "Пришлите тезисы, идею или короткое описание — я помогу оформить это в нужном формате.".format(
                desc=ASSISTANT_DESCRIPTIONS[mode]
            ),
            chat_id, c.message.message_id, parse_mode="Markdown", reply_markup=kb
        )

    elif data == "switch_assistant":
        bot.answer_callback_query(c.id)
        # всегда отправляем новое сообщение (после картинки редактировать нельзя)
        msg = bot.send_message(chat_id, "Выберите ассистента:", reply_markup=assistants_menu())
        track_message(chat_id, msg)

    elif data == "open_settings":
        bot.answer_callback_query(c.id)
        mode = st["mode"]
        if not mode:
            msg = bot.send_message(chat_id, "Сначала выберите ассистента:", reply_markup=assistants_menu())
            track_message(chat_id, msg)
        else:
            # показываем настройки в новом сообщении
            show_mode_settings(chat_id, None, mode)

    elif data.startswith("settings_"):
        mode = data.split("_", 1)[1]
        show_mode_settings(chat_id, c.message.message_id, mode)

    elif data.startswith("pii_toggle_"):
        mode = data.split("_", 2)[2]
        if mode != "faraday":
            st["settings"][mode]["pii"] = not st["settings"][mode]["pii"]
        show_mode_settings(chat_id, c.message.message_id, mode)

    elif data.startswith("temp_set_"):
        parts = data.split("_")
        mode = parts[2]
        val = parts[3]
        st["settings"][mode]["temp"] = int(val)
        show_mode_settings(chat_id, c.message.message_id, mode)

    elif data == "reset_img_ctx":
        st["last_image_prompt"] = None
        bot.answer_callback_query(c.id, "Контекст последней картинки очищен.")
        msg = bot.send_message(
            chat_id,
            "♻️ Контекст последнего изображения сброшен.\n"
            "Следующий запрос ассистент воспримет как новый."
        )
        track_message(chat_id, msg)

    elif data == "projects_menu":
        show_projects_menu(chat_id, c.message.message_id)

    elif data == "back_main":
        bot.answer_callback_query(c.id)
        bot.edit_message_text("Выберите ассистента:", chat_id, c.message.message_id, reply_markup=assistants_menu())

    elif data == "project_create":
        st["project_flow"] = "create_name"
        bot.answer_callback_query(c.id)
        bot.edit_message_text(
            "🆕 Создание проекта\n\n"
            "Отправьте в чат название нового проекта.\n"
            "Например: *«Зимний сбор вещей»* или *«Фестиваль волонтёров»*.",
            chat_id, c.message.message_id, parse_mode="Markdown"
        )

    elif data == "project_switch":
        bot.answer_callback_query(c.id)
        projects = st["projects"]
        kb = types.InlineKeyboardMarkup()
        if projects:
            for p in projects:
                kb.add(types.InlineKeyboardButton(p, callback_data="project_select_{p}".format(p=p)))
        kb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="back_main"))
        bot.edit_message_text(
            "Выберите проект, с которым хотите сейчас работать:",
            chat_id, c.message.message_id, reply_markup=kb
        )

    elif data.startswith("project_select_"):
        project_name = data.replace("project_select_", "", 1)
        st["project"] = project_name
        bot.answer_callback_query(c.id)
        bot.edit_message_text(
            "👌 Активен проект *«{name}»*.\n\n"
            "Теперь все ваши запросы и ответы бота относятся к этому проекту.".format(name=project_name),
            chat_id, c.message.message_id, parse_mode="Markdown",
            reply_markup=assistants_menu()
        )

    elif data == "project_members":
        bot.answer_callback_query(c.id)
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="projects_menu"))
        bot.edit_message_text(
            "👥 Участники проекта\n\n"
            "Бот не может сам добавлять людей в чаты — это ограничение Telegram.\n\n"
            "Как работать вместе:\n"
            "1️⃣ Создайте групповой чат в Telegram.\n"
            "2️⃣ Добавьте туда бота.\n"
            "3️⃣ Договоритесь использовать одно и то же название проекта.\n\n"
            "Так у вас будет общее пространство для задач, а бот поможет с текстами, картинками и аналитикой.",
            chat_id, c.message.message_id, reply_markup=kb
        )

    elif data.startswith("faraday_mode_"):
        mode_val = data.split("_", 2)[2]  # analytics / content_plan
        st["faraday_mode"] = mode_val
        label = "Сбор аналитики" if mode_val == "analytics" else "Контент-план"
        bot.answer_callback_query(c.id, "Режим Фарадея: " + label)
        show_mode_settings(chat_id, c.message.message_id, "faraday")

    elif data == "faraday_pick_channel":
        bot.answer_callback_query(c.id)
        if not CHANNEL_STATS:
            kb = types.InlineKeyboardMarkup()
            kb.add(types.InlineKeyboardButton("⬅️ Назад к настройкам", callback_data="settings_faraday"))
            bot.edit_message_text(
                "Пока я не вижу ни одного канала, где могу собирать статистику.\n\n"
                "Добавьте бота админом в ваш канал, подождите появления нескольких постов "
                "и вернитесь в этот раздел.",
                chat_id, c.message.message_id, reply_markup=kb
            )
            return

        kb = types.InlineKeyboardMarkup()
        for ch_id, info in CHANNEL_STATS.items():
            title = info.get("title") or ("ID " + str(ch_id))
            kb.add(
                types.InlineKeyboardButton(
                    title, callback_data="faraday_ch_{id}".format(id=ch_id)
                )
            )
        kb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="settings_faraday"))
        bot.edit_message_text(
            "Выберите канал, по которому будем собирать статистику:",
            chat_id, c.message.message_id, reply_markup=kb
        )

    elif data.startswith("faraday_ch_"):
        _, _, raw_id = data.partition("faraday_ch_")
        try:
            ch_id = int(raw_id)
        except ValueError:
            ch_id = None

        if ch_id is not None:
            st["faraday_channel_id"] = ch_id
            bot.answer_callback_query(c.id, "Канал выбран")
        else:
            bot.answer_callback_query(c.id, "Не удалось распознать канал")

        show_mode_settings(chat_id, c.message.message_id, "faraday")

    elif data == "faraday_plan_use_stats_toggle":
        current = st.get("faraday_use_stats_for_plan", True)
        st["faraday_use_stats_for_plan"] = not current
        bot.answer_callback_query(c.id)
        show_mode_settings(chat_id, c.message.message_id, "faraday")

    elif data == "faraday_stats":
        bot.answer_callback_query(c.id)

        ch_id = st.get("faraday_channel_id")
        if ch_id is None:
            kb = types.InlineKeyboardMarkup()
            kb.add(types.InlineKeyboardButton("📡 Выбрать канал", callback_data="faraday_pick_channel"))
            kb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="mode_faraday"))
            bot.edit_message_text(
                "Чтобы показать статистику, нужно выбрать канал.\n\n"
                "Перейдите в выбор каналов или укажите его в настройках.",
                chat_id, c.message.message_id, reply_markup=kb
            )
            return

        text = format_channel_stats_text(ch_id)
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton("⬅️ Назад к ассистенту", callback_data="mode_faraday"))
        bot.edit_message_text(
            text,
            chat_id, c.message.message_id, parse_mode="Markdown", reply_markup=kb
        )

    elif data == "faraday_plan":
        bot.answer_callback_query(c.id)

        ch_id = st.get("faraday_channel_id")
        use_stats = st.get("faraday_use_stats_for_plan", True)
        temp = st["settings"]["faraday"]["temp"]

        if use_stats and ch_id is None:
            kb = types.InlineKeyboardMarkup()
            kb.add(types.InlineKeyboardButton("📡 Выбрать канал", callback_data="faraday_pick_channel"))
            kb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="mode_faraday"))
            bot.edit_message_text(
                "Чтобы использовать статистику для контент-плана, сначала нужно выбрать канал.\n\n"
                "Вы можете также отключить учёт статистики в настройках режима «Контент-план».",
                chat_id, c.message.message_id, reply_markup=kb
            )
            return

        if use_stats and ch_id is not None:
            stats_text = format_channel_stats_text(ch_id)
            plan_intro = (
                "🧠 *Черновик контент-плана*\n\n"
                "Я бы использовал статистику по выбранному каналу и температуру *{t}*.\n\n"
                "Ниже — сводка, на основе которой позже можно будет строить реальный план:\n\n"
            ).format(t=temp)
            text = plan_intro + stats_text
        else:
            text = (
                "🧠 *Черновик контент-плана*\n\n"
                "Сейчас режим «Контент-план» настроен без учёта статистики постов.\n\n"
                "Позже здесь появится логика генерации контент-плана с помощью модели ИИ."
            )

        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton("⬅️ Назад к ассистенту", callback_data="mode_faraday"))
        bot.edit_message_text(
            text,
            chat_id, c.message.message_id, parse_mode="Markdown", reply_markup=kb
        )

    else:
        bot.answer_callback_query(c.id, "Функция в разработке 🙂")


def show_mode_settings(chat_id, msg_id, mode):
    """
    Если msg_id указан -> редактируем существующее сообщение.
    Если msg_id == None -> отправляем новое сообщение.
    """
    st = STATE[chat_id]
    kb = types.InlineKeyboardMarkup()
    temp = st["settings"][mode]["temp"]
    temp_desc = {
        1: "1 — базовый: аккуратно и предсказуемо",
        2: "2 — баланс: немного креатива, но без перегибов",
        3: "3 — креатив: более необычные формулировки и стиль",
    }[temp]

    if mode == "faraday":
        current_f_mode = st.get("faraday_mode", "analytics")
        faraday_channel_id = st.get("faraday_channel_id")
        use_stats = st.get("faraday_use_stats_for_plan", True)

        kb.row(
            types.InlineKeyboardButton(
                "📥 Сбор аналитики" + (" ✅" if current_f_mode == "analytics" else ""),
                callback_data="faraday_mode_analytics"
            ),
            types.InlineKeyboardButton(
                "🧠 Контент-план" + (" ✅" if current_f_mode == "content_plan" else ""),
                callback_data="faraday_mode_content_plan"
            ),
        )

        if current_f_mode == "analytics":
            kb.add(types.InlineKeyboardButton("📡 Выбрать канал", callback_data="faraday_pick_channel"))
            if faraday_channel_id is not None:
                kb.add(types.InlineKeyboardButton("📊 Статистика по каналу", callback_data="faraday_stats"))
        else:
            use_txt = "Вкл" if use_stats else "Выкл"
            kb.add(
                types.InlineKeyboardButton(
                    "📈 Учитывать статистику постов: {u}".format(u=use_txt),
                    callback_data="faraday_plan_use_stats_toggle"
                )
            )

        kb.row(
            types.InlineKeyboardButton("1", callback_data="temp_set_{m}_1".format(m=mode)),
            types.InlineKeyboardButton("2", callback_data="temp_set_{m}_2".format(m=mode)),
            types.InlineKeyboardButton("3", callback_data="temp_set_{m}_3".format(m=mode)),
        )
        kb.add(types.InlineKeyboardButton("⬅️ Назад к ассистенту", callback_data="mode_{m}".format(m=mode)))

        if current_f_mode == "analytics":
            ch_txt = "не выбран"
            if faraday_channel_id is not None:
                meta = CHANNEL_STATS.get(faraday_channel_id)
                if meta:
                    ch_txt = meta.get("title") or ("ID " + str(faraday_channel_id))
                else:
                    ch_txt = "ID {id} (данных пока нет)".format(id=faraday_channel_id)

            text = (
                status_header(chat_id) + "\n\n"
                "*Настройки режима:* {mode}\n\n"
                "Сейчас выбран режим: *Сбор аналитики*.\n\n"
                "🔸 *Канал для анализа*\n"
                "Выберите Telegram-канал, из которого бот будет собирать статистику по постам.\n"
                "Текущий канал: *{ch}*.\n\n"
                "🔸 *Температура собеседника*\n"
                "Определяет, насколько смелыми будут интерпретации и формулировки:\n"
                "Текущий уровень: *{temp_desc}*.\n\n"
                "1 — максимально аккуратно и консервативно.\n"
                "2 — сбалансированно.\n"
                "3 — более креативно и гипотезно."
            ).format(mode=ASSISTANTS[mode], temp_desc=temp_desc, ch=ch_txt)
        else:
            use_txt = "включено" if use_stats else "выключено"
            text = (
                status_header(chat_id) + "\n\n"
                "*Настройки режима:* {mode}\n\n"
                "Сейчас выбран режим: *Контент-план*.\n\n"
                "🔸 *Учитывать статистику постов*\n"
                "Если опция включена, при формировании контент-плана бот будет ориентироваться на уже собранную "
                "статистику по постам выбранного канала.\n"
                "Текущее состояние: *{use}*.\n\n"
                "🔸 *Температура собеседника*\n"
                "Влияет на креативность и смелость предложений в контент-плане:\n"
                "Текущий уровень: *{temp_desc}*."
            ).format(mode=ASSISTANTS[mode], temp_desc=temp_desc, use=use_txt)

    else:
        pii = st["settings"][mode]["pii"]
        pii_txt = "Вкл" if pii else "Выкл"
        kb.add(types.InlineKeyboardButton(
            "🛡 Маскирование ПДн: {p}".format(p=pii_txt),
            callback_data="pii_toggle_{m}".format(m=mode)
        ))
        kb.row(
            types.InlineKeyboardButton("1", callback_data="temp_set_{m}_1".format(m=mode)),
            types.InlineKeyboardButton("2", callback_data="temp_set_{m}_2".format(m=mode)),
            types.InlineKeyboardButton("3", callback_data="temp_set_{m}_3".format(m=mode)),
        )
        kb.add(types.InlineKeyboardButton("⬅️ Назад к ассистенту", callback_data="mode_{m}".format(m=mode)))

        text = (
            status_header(chat_id) + "\n\n"
            "*Настройки режима:* {mode}\n\n"
            "🔸 *Маскирование персональных данных*\n"
            "Если включено, все ваши сообщения перед отправкой в модель проходят через функцию маскирования.\n"
            "Телефоны, почта, карты, ФИО, паспортные данные и другие чувствительные фрагменты будут заменены на маркеры.\n"
            "Из-за этого ответ может формироваться чуть дольше.\n\n"
            "Текущий статус: *{pii}*.\n\n"
            "🔸 *Температура собеседника*\n"
            "Настраивает креативность ответов по трёхбалльной шкале:\n"
            "Текущий уровень: *{temp_desc}*.\n\n"
            "1 — базовый: максимально аккуратно и предсказуемо.\n"
            "2 — баланс: немного креатива, но текст остаётся понятным и безопасным.\n"
            "3 — креатив: больше необычных формулировок и стилизации."
        ).format(mode=ASSISTANTS[mode], pii=pii_txt, temp_desc=temp_desc)

    if msg_id is not None:
        bot.edit_message_text(text, chat_id, msg_id, parse_mode="Markdown", reply_markup=kb)
    else:
        msg = bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=kb)
        track_message(chat_id, msg)


def show_projects_menu(chat_id, msg_id=None):
    kb = types.InlineKeyboardMarkup()
    kb.add(
        types.InlineKeyboardButton("🆕 Создать проект", callback_data="project_create"),
        types.InlineKeyboardButton("📂 Выбрать проект", callback_data="project_switch"),
        types.InlineKeyboardButton("👥 Участники", callback_data="project_members"),
    )
    kb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="back_main"))
    txt = (
        "📁 *Проекты*\n\n"
        "Проект — это отдельное рабочее пространство, в рамках которого вы общаетесь с ботом.\n"
        "Так проще разделять задачи по направлениям, городам, мероприятиям или командам.\n\n"
        "Вы можете:\n"
        "• создать новый проект,\n"
        "• переключиться на уже существующий,\n"
        "• посмотреть, как подключать участников."
    )
    if msg_id is not None:
        bot.edit_message_text(txt, chat_id, msg_id, parse_mode="Markdown", reply_markup=kb)
    else:
        msg = bot.send_message(chat_id, txt, parse_mode="Markdown", reply_markup=kb)
        track_message(chat_id, msg)


def call_model_api_stub(mode, user_text, temp):
    """
    Заглушка для текстовой ИИ — чтобы интерфейс уже работал,
    а логика вызова модели добавилась позже.
    """
    style_hint = {
        1: "Ответ будет максимально аккуратным и предсказуемым.",
        2: "Ответ будет сбалансированным: немного креатива, но без перегибов.",
        3: "Ответ будет более смелым и стилизованным.",
    }[temp]

    if mode in ("albert", "richard"):
        return (
            "*Черновик текста (режим {mode}):*\n\n"
            "_{hint}_\n\n"
            "Здесь позже появится сгенерированный текст на основе ваших тезисов."
        ).format(mode=ASSISTANTS[mode], hint=style_hint)
    elif mode in ("newton", "curie"):
        return (
            "*Черновик промпта для изображения (режим {mode}):*\n\n"
            "_{hint}_\n\n"
            "Здесь позже появится готовый промпт для генерации картинки."
        ).format(mode=ASSISTANTS[mode], hint=style_hint)
    else:
        return (
            "*Аналитика контента (режим {mode}):*\n\n"
            "_{hint}_\n\n"
            "Здесь позже появится разбор метрик и рекомендации на основе данных."
        ).format(mode=ASSISTANTS[mode], hint=style_hint)


bot.infinity_polling()
