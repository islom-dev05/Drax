from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def registration_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Пройти регистрацию",
                    callback_data="registration_start",
                )
            ]
        ]
    )