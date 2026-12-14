import asyncio
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from aiogram import BaseMiddleware, Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = [
    int(x.strip())
    for x in os.getenv("ADMIN_IDS", "").split(",")
    if x.strip().isdigit()
]

bot = Bot(BOT_TOKEN)
dp = Dispatcher()


class WorkingHoursMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        now = datetime.now(ZoneInfo("Europe/Moscow"))
        is_weekday = now.weekday() < 5  # пн–пт
        is_working_hour = 8 <= now.hour < 19

        if not (is_weekday and is_working_hour):
            if isinstance(event, Message):
                await event.answer(
                    "Сейчас кафе не принимает предзаказы.\n"
                    "Мы работаем по будням с 8:00 до 19:00 (МСК).\n"
                    "Напишите нам в рабочее время — и мы всё оформим."
                )
            return
        return await handler(event, data)


dp.message.outer_middleware(WorkingHoursMiddleware())


class Order(StatesGroup):
    slot = State()
    name = State()
    time = State()
    order = State()
    confirm = State()


def slot_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Завтрак до 11:00")],
            [KeyboardButton(text="Кофе-пауза 15:00–18:00")],
            [KeyboardButton(text="Тихая комната (встреча/созвон)")],
            [KeyboardButton(text="Отмена")],
        ],
        resize_keyboard=True,
    )


def confirm_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Подтвердить")],
            [KeyboardButton(text="Отмена")],
        ],
        resize_keyboard=True,
    )


@dp.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "Здравствуйте! Это предзаказ в кафе La Mancha.\n"
        "Выберите, что хотите оформить:",
        reply_markup=slot_kb(),
    )
    await state.set_state(Order.slot)


@dp.message(Order.slot)
async def process_slot(message: Message, state: FSMContext):
    if message.text == "Отмена":
        await state.clear()
        await message.answer("Заказ отменён.", reply_markup=ReplyKeyboardRemove())
        return

    allowed = {
        "Завтрак до 11:00",
        "Кофе-пауза 15:00–18:00",
        "Тихая комната (встреча/созвон)",
    }
    if message.text not in allowed:
        await message.answer("Пожалуйста, выберите вариант кнопкой.")
        return

    await state.update_data(slot=message.text)
    await message.answer("Как вас зовут?", reply_markup=ReplyKeyboardRemove())
    await state.set_state(Order.name)


@dp.message(Order.name)
async def process_name(message: Message, state: FSMContext):
    if message.text == "Отмена":
        await state.clear()
        await message.answer("Заказ отменён.", reply_markup=ReplyKeyboardRemove())
        return

    await state.update_data(name=message.text)
    await message.answer(
        "На какое время приготовить / забронировать?\n"
        "Например: 10:30 или 16:00"
    )
    await state.set_state(Order.time)


@dp.message(Order.time)
async def process_time(message: Message, state: FSMContext):
    if message.text == "Отмена":
        await state.clear()
        await message.answer("Заказ отменён.", reply_markup=ReplyKeyboardRemove())
        return

    await state.update_data(time=message.text)
    await message.answer(
        "Напишите состав заказа или детали (сколько человек, нужен ли Wi-Fi/розетка и т.д.):"
    )
    await state.set_state(Order.order)


@dp.message(Order.order)
async def process_order(message: Message, state: FSMContext):
    if message.text == "Отмена":
        await state.clear()
        await message.answer("Заказ отменён.", reply_markup=ReplyKeyboardRemove())
        return

    await state.update_data(order=message.text)
    data = await state.get_data()

    await message.answer(
        "Проверьте заявку:\n\n"
        f"Формат: {data['slot']}\n"
        f"Имя: {data['name']}\n"
        f"Время: {data['time']}\n"
        f"Детали: {data['order']}\n\n"
        "Всё верно?",
        reply_markup=confirm_kb(),
    )
    await state.set_state(Order.confirm)


@dp.message(Order.confirm)
async def process_confirm(message: Message, state: FSMContext):
    if message.text == "Отмена":
        await state.clear()
        await message.answer("Заказ отменён.", reply_markup=ReplyKeyboardRemove())
        return

    if message.text != "Подтвердить":
        await message.answer("Нажмите «Подтвердить» или «Отмена».")
        return

    data = await state.get_data()
    username = f"@{message.from_user.username}" if message.from_user.username else str(message.from_user.id)

    admin_text = (
        "🆕 НОВАЯ ЗАЯВКА\n\n"
        f"Формат: {data['slot']}\n"
        f"Имя: {data['name']}\n"
        f"Время: {data['time']}\n"
        f"Детали: {data['order']}\n"
        f"Клиент: {username}"
    )

    if not ADMIN_IDS:
        print("ВНИМАНИЕ: не задана переменная ADMIN_IDS")

    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, admin_text)
        except Exception as e:
            print(f"Ошибка отправки админу {admin_id}: {e}")

    await message.answer(
        "Спасибо! Заявка принята. Мы подтвердим её в рабочее время.",
        reply_markup=ReplyKeyboardRemove(),
    )
    await state.clear()


async def main():
    if not BOT_TOKEN:
        raise RuntimeError("Не задана переменная окружения BOT_TOKEN")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())