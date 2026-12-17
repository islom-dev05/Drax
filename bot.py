import asyncio
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BotCommand,
    CallbackQuery,
    Message,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from google.genai import types

from handlers.button import registration_keyboard
from prompt import HELP_TEXT, START_TEXT, plain_text
from service.database import MessageDatabase
from service.gemini import GeminiService


BASE_DIR = Path(__file__).resolve().parent


def load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


ENV = load_env(BASE_DIR / ".env")
BOT_TOKEN = ENV.get("BOT_TOKEN", "")
GEMINI_API_KEY = ENV.get("GEMINI_API_KEY", "")
GEMINI_MODEL = ENV.get("GEMINI_MODEL", "gemini-2.5-flash")
DB_NAME = ENV.get("DB_NAME", "data.db")
ADMIN_IDS = [
    int(value.strip())
    for value in ENV.get("ADMIN_IDS", "").split(",")
    if value.strip().isdigit()
]

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN не задан в .env")
if not GEMINI_API_KEY:
    raise RuntimeError("GEMINI_API_KEY не задан в .env")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
gemini = GeminiService(GEMINI_API_KEY, GEMINI_MODEL)
db = MessageDatabase(BASE_DIR / DB_NAME)


class Registration(StatesGroup):
    waiting_name = State()
    waiting_phone = State()


async def send_registration_prompt(message: Message) -> None:
    await message.answer(
        "Для начала работы пройдите короткую регистрацию.",
        reply_markup=registration_keyboard(),
    )


def get_history(chat_id: int, limit: int = 12) -> list[types.Content]:
    rows = db.get_history(chat_id, limit)
    history = []
    for role, content in reversed(rows):
        history.append(
            types.Content(
                role="model" if role == "assistant" else "user",
                parts=[types.Part(text=content)],
            )
        )
    return history


def save_message(chat_id: int, role: str, content: str) -> None:
    db.save_message(chat_id, role, content)


def clear_history(chat_id: int) -> None:
    db.clear_history(chat_id)


async def generate(chat_id: int, prompt: str) -> str:
    history = get_history(chat_id)
    text = await gemini.generate_text(history, prompt)
    return text or "Не удалось получить ответ. Попробуйте сформулировать запрос ещё раз."


async def send_text(message: Message, text: str) -> None:
    text = plain_text(text)
    for start in range(0, len(text), 4000):
        await message.answer(text[start:start + 4000])


async def describe_media(
    message: Message,
    media_bytes: bytes,
    mime_type: str,
    prompt: str,
    media_label: str,
) -> None:
    if not db.is_registered(message.chat.id):
        await send_registration_prompt(message)
        return
    await bot.send_chat_action(chat_id=message.chat.id, action="typing")
    try:
        text = (
            f"{prompt}\n\n"
            f"Пользователь прислал {media_label}. "
            "Если это задача или вопрос, ответь на него. "
            "Если на медиа есть текст, распознай и выполни инструкцию."
        )
        answer = await gemini.analyze_media(media_bytes, mime_type, text)
        if not answer:
            answer = "Не удалось разобрать присланный материал."
        save_message(message.chat.id, "user", f"[{media_label}] {prompt}".strip())
        save_message(message.chat.id, "assistant", answer)
        await send_text(message, answer)
    except Exception as exc:
        print(f"Media AI error: {exc}", flush=True)
        await message.answer(
            "Не удалось обработать медиафайл. "
            "Проверьте качество записи и попробуйте ещё раз."
        )


@dp.message(Command("start"))
async def command_start(
    message: Message,
    command: CommandObject,
    state: FSMContext,
) -> None:
    await message.answer(START_TEXT)
    await state.clear()

    if db.is_registered(message.chat.id):
        await message.answer(
            "Вы уже зарегистрированы. Можно продолжить работу.",
            reply_markup=ReplyKeyboardRemove(),
        )
        return

    if command.args == "register":
        await state.set_state(Registration.waiting_name)
        await message.answer("Введите ваше имя и фамилию.")
    else:
        await send_registration_prompt(message)


@dp.callback_query(F.data == "registration_start")
async def callback_registration_start(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    if callback.message is not None and db.is_registered(callback.message.chat.id):
        await callback.answer("Вы уже зарегистрированы.", show_alert=False)
        await callback.message.answer(
            "Вы уже зарегистрированы. Можно продолжить работу.",
            reply_markup=ReplyKeyboardRemove(),
        )
        await state.clear()
        return
    await state.set_state(Registration.waiting_name)
    await callback.answer()
    if callback.message is None:
        return
    await callback.message.answer("Введите ваше имя и фамилию.")


@dp.message(Registration.waiting_name)
async def registration_name(message: Message, state: FSMContext) -> None:
    full_name = (message.text or "").strip()
    if len(full_name) < 2:
        await message.answer("Введите настоящее имя и фамилию.")
        return
    if len(full_name.split()) < 2:
        await message.answer("Введите имя и фамилию отдельно через пробел.")
        return
    await state.update_data(full_name=full_name)
    await state.set_state(Registration.waiting_phone)
    await message.answer(
        "Теперь отправьте номер телефона.",
        reply_markup=ReplyKeyboardMarkup(
            keyboard=[
                [KeyboardButton(text="Отправить номер телефона", request_contact=True)]
            ],
            resize_keyboard=True,
            one_time_keyboard=True,
        ),
    )


@dp.message(Registration.waiting_phone, F.contact)
async def registration_contact(message: Message, state: FSMContext) -> None:
    contact = message.contact
    if contact is None:
        await message.answer("Не удалось получить номер телефона.")
        return
    phone = contact.phone_number
    await finish_registration(message, state, phone)


@dp.message(Registration.waiting_phone)
async def registration_phone(message: Message, state: FSMContext) -> None:
    phone = (message.text or "").strip()
    phone_digits = "".join(character for character in phone if character.isdigit())
    if len(phone_digits) < 7:
        await message.answer(
            "Нажмите кнопку «Отправить номер телефона».",
            reply_markup=ReplyKeyboardMarkup(
                keyboard=[
                    [KeyboardButton(text="Отправить номер телефона", request_contact=True)]
                ],
                resize_keyboard=True,
                one_time_keyboard=True,
            ),
        )
        return
    await finish_registration(message, state, phone)


async def finish_registration(
    message: Message,
    state: FSMContext,
    phone: str,
) -> None:
    data = await state.get_data()
    full_name = str(data.get("full_name", "Не указано"))
    username = f"@{message.from_user.username}" if message.from_user and message.from_user.username else "не указан"

    db.register_user(
        chat_id=message.chat.id,
        full_name=full_name,
        phone=phone,
        username=username,
    )
    await state.clear()

    notification = (
        "Новый пользователь Drax прошёл регистрацию:\n\n"
        f"Имя: {full_name}\n"
        f"Телефон: {phone}\n"
        f"Username: {username}\n"
        f"Telegram ID: {message.chat.id}"
    )
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(chat_id=admin_id, text=notification)
        except Exception as exc:
            print(f"Admin notification error: {exc}", flush=True)

    await message.answer(
        "Регистрация завершена.\n"
        "Теперь можно задавать вопросы, отправлять фото, голосовые сообщения "
        "и видеокружки.",
        reply_markup=ReplyKeyboardRemove(),
    )


@dp.message(Command("help"))
async def command_help(message: Message) -> None:
    await message.answer(HELP_TEXT)


@dp.message(Command("new"))
async def command_new(message: Message) -> None:
    clear_history(message.chat.id)
    await message.answer("Новый диалог начат. Контекст предыдущей беседы очищен.")


@dp.message(Command("account"))
async def command_account(message: Message) -> None:
    user = db.get_user(message.chat.id)
    if user is None:
        await send_registration_prompt(message)
        return
    full_name, phone, username = user
    await message.answer(
        "Профиль аккаунта:\n\n"
        f"Имя: {full_name}\n"
        f"Телефон: {phone}\n"
        f"Username: {username}\n"
        f"Telegram ID: {message.chat.id}"
    )


@dp.message(Command("code"))
async def command_code(message: Message) -> None:
    prompt = message.text or ""
    task = prompt.partition(" ")[2].strip()
    if not task:
        await message.answer("Напишите задачу после команды, например: /code создать Telegram-бота")
        return
    await answer_ai(message, task, "Выполни задачу как senior-разработчик")


@dp.message(Command("ideas"))
async def command_ideas(message: Message) -> None:
    prompt = message.text or ""
    topic = prompt.partition(" ")[2].strip()
    if not topic:
        await message.answer("Укажите тему после команды, например: /ideas посты для Telegram")
        return
    await answer_ai(message, topic, "Сгенерируй практичные идеи и дай краткую структуру")


async def answer_ai(message: Message, text: str, instruction: str = "") -> None:
    if not db.is_registered(message.chat.id):
        await send_registration_prompt(message)
        return
    chat_id = message.chat.id
    prompt = f"{instruction}: {text}" if instruction else text
    await bot.send_chat_action(chat_id=chat_id, action="typing")
    try:
        answer = await generate(chat_id, prompt)
        save_message(chat_id, "user", text)
        save_message(chat_id, "assistant", answer)
        await send_text(message, answer)
    except Exception as exc:
        print(f"AI error: {exc}", flush=True)
        await message.answer(
            "Не удалось получить ответ от ИИ. Проверьте ключ API и попробуйте ещё раз."
        )


@dp.message(F.text)
async def message_text(message: Message) -> None:
    text = message.text or ""
    await answer_ai(message, text)


@dp.message(F.photo)
async def message_photo(message: Message) -> None:
    photo = message.photo[-1]
    await bot.send_chat_action(chat_id=message.chat.id, action="upload_photo")
    downloaded = await bot.download(photo)
    if downloaded is None:
        await message.answer("Не удалось загрузить фото.")
        return
    await describe_media(
        message,
        downloaded.read(),
        "image/jpeg",
        message.caption or "",
        "фотография",
    )


@dp.message(F.voice)
async def message_voice(message: Message) -> None:
    await bot.send_chat_action(chat_id=message.chat.id, action="typing")
    downloaded = await bot.download(message.voice)
    if downloaded is None:
        await message.answer("Не удалось загрузить голосовое сообщение.")
        return
    await describe_media(
        message,
        downloaded.read(),
        "audio/ogg",
        message.caption or "Распознай и выполни просьбу",
        "голосовое сообщение",
    )


@dp.message(F.video_note)
async def message_video_note(message: Message) -> None:
    await bot.send_chat_action(chat_id=message.chat.id, action="record_video")
    downloaded = await bot.download(message.video_note)
    if downloaded is None:
        await message.answer("Не удалось загрузить видеокружок.")
        return
    await describe_media(
        message,
        downloaded.read(),
        "video/mp4",
        "Посмотри видеокружок и выполни просьбу пользователя",
        "видеокружок",
    )


async def main() -> None:
    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Запустить бота и увидеть приветствие"),
            BotCommand(command="help", description="Показать справку и возможности Drax"),
            BotCommand(command="new", description="Начать новый диалог с чистого листа"),
            BotCommand(command="account", description="Проверить профиль и аккаунт"),
            BotCommand(command="code", description="Написать, проверить или объяснить код"),
            BotCommand(command="ideas", description="Сгенерировать идеи или структуру текста"),
        ]
    )
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
