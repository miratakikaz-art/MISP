import sqlite3
import asyncio
from aiogram import Bot, Dispatcher, F
from aiogram.types import (
    Message, CallbackQuery,
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardRemove
)
from aiogram.filters import Command
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext

# === ТОКЕНЫ ===
STUDENT_TOKEN = "8376266949:AAGCbgIXihbqXVFj6pUafg0jJhbux5AoiDM"
TUTOR_TOKEN = "8409299247:AAGRwtVnUU9LyOJAkC_eh0wnkCtSDtwwd2w"

# === АДМИН ===
ADMIN_ID = 5890694319

# === БАЗА ДАННЫХ ===
db = sqlite3.connect("requests.db", check_same_thread=False)
cursor = db.cursor()


cursor.execute("""
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER,
    school TEXT,
    subject TEXT,
    topic TEXT,
    price INTEGER
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS offers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER,
    tutor_id INTEGER,
    price INTEGER
)
""")



cursor.execute("""
CREATE TABLE IF NOT EXISTS active_orders (
    req_id INTEGER PRIMARY KEY,
    tutor_id INTEGER,
    price INTEGER,
    student_id INTEGER
)
""")

# === Таблица для уроков ===
cursor.execute("""
CREATE TABLE IF NOT EXISTS lessons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tutor_id INTEGER,
    student_id INTEGER,
    req_id INTEGER,
    date TEXT,
    time TEXT,
    place TEXT,
    status TEXT DEFAULT 'scheduled'
)
""")
# === Таблица тьюторов (если ещё нет) ===
cursor.execute("""
CREATE TABLE IF NOT EXISTS tutors (
    id INTEGER PRIMARY KEY,
    name TEXT,
    rating REAL DEFAULT 5
)
""")

# === Таблица рейтингов ===
cursor.execute("""
CREATE TABLE IF NOT EXISTS ratings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tutor_id INTEGER,
    student_id INTEGER,
    lesson_id INTEGER,
    rating INTEGER CHECK(rating BETWEEN 1 AND 5),
    feedback TEXT
)
""")
# Добавляем колонку price, если её нет
try:
    cursor.execute("ALTER TABLE lessons ADD COLUMN price INTEGER;")
    db.commit()
except sqlite3.OperationalError:
    # Колонка уже есть — пропускаем
    pass




# === СПИСОК ШКОЛ ===
SCHOOLS = [
    "ШИТиИ",
    "МШЭ",
    "НГД",
    "КМА",
    "Школа прикладной математики",
    "Бизнес-школа",
    "Школа химической инженерии",
    "Школа материаловедения и зеленых технологий",
    "Школа геологии",
    "Школа естественных и социальных наук"
]

# === БОТЫ ===
student_bot = Bot(token=STUDENT_TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
tutor_bot = Bot(token=TUTOR_TOKEN, default=DefaultBotProperties(parse_mode="HTML"))

student_dp = Dispatcher(storage=MemoryStorage())
tutor_dp = Dispatcher(storage=MemoryStorage())

# ====================== СТУДЕНТ ======================
class NewRequest(StatesGroup):
    choosing_school = State()
    entering_subject = State()
    entering_topic = State()
    entering_price = State()
    confirming = State()
    editing_field = State()

class EditRequest(StatesGroup):
    choosing_field = State()
    choosing_school = State()
    entering_subject = State()
    entering_topic = State()
    entering_price = State()
class LessonDetails(StatesGroup):
    waiting_for_date = State()
    waiting_for_time = State()
    waiting_for_place = State()
class TutorRegister(StatesGroup):
    waiting_for_name = State()

student_main_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="➕ Новая заявка")],
        [KeyboardButton(text="📋 Мои заявки")]
    ],
    resize_keyboard=True
)

def get_school_kb():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=s)] for s in SCHOOLS] + [[KeyboardButton(text="⬅️ Отмена")]],
        resize_keyboard=True
    )

@student_dp.message(Command("start"))
async def start_student(message: Message):
    await message.answer("👋 Привет, студент! Выберите действие:", reply_markup=student_main_kb)

# === СОЗДАНИЕ ЗАЯВКИ ===
@student_dp.message(F.text == "➕ Новая заявка")
async def new_request(message: Message, state: FSMContext):
    await message.answer("🏫 Выберите школу:", reply_markup=get_school_kb())
    await state.set_state(NewRequest.choosing_school)

@student_dp.message(NewRequest.choosing_school)
async def choose_school(message: Message, state: FSMContext):
    if message.text == "⬅️ Отмена":
        await state.clear()
        await message.answer("❌ Создание заявки отменено.", reply_markup=student_main_kb)
        return
    if message.text not in SCHOOLS:
        await message.answer("❌ Выберите школу кнопкой снизу.")
        return

    await state.update_data(school=message.text)
    await message.answer("📖 Введите название предмета:", reply_markup=ReplyKeyboardRemove())
    await state.set_state(NewRequest.entering_subject)

@student_dp.message(NewRequest.entering_subject)
async def enter_subject(message: Message, state: FSMContext):
    await state.update_data(subject=message.text.strip())
    await message.answer("📝 Введите тему:")
    await state.set_state(NewRequest.entering_topic)

@student_dp.message(NewRequest.entering_topic)
async def enter_topic(message: Message, state: FSMContext):
    await state.update_data(topic=message.text.strip())
    await message.answer("💰 Введите цену в тенге:")
    await state.set_state(NewRequest.entering_price)

@student_dp.message(NewRequest.entering_price)
async def enter_price(message: Message, state: FSMContext):
    try:
        price = int(message.text)
    except ValueError:
        await message.answer("❌ Введите число!")
        return

    await state.update_data(price=price)
    await send_confirmation(message, state)

async def send_confirmation(message_or_callback, state: FSMContext):
    data = await state.get_data()
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm_save"),
             InlineKeyboardButton(text="✏️ Изменить", callback_data="confirm_edit")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="confirm_cancel")]
        ]
    )
    text = (
        f"📋 Проверьте заявку:\n\n"
        f"🏫 Школа: {data['school']}\n"
        f"📖 Предмет: {data['subject']}\n"
        f"📝 Тема: {data['topic']}\n"
        f"💰 Цена: {data['price']} тг"
    )
    if isinstance(message_or_callback, Message):
        await message_or_callback.answer(text, reply_markup=keyboard)
    else:
        await message_or_callback.message.edit_text(text, reply_markup=keyboard)

    await state.set_state(NewRequest.confirming)

@student_dp.callback_query(F.data == "confirm_save")
async def confirm_save(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    cursor.execute(
        "INSERT INTO requests (student_id, school, subject, topic, price) VALUES (?, ?, ?, ?, ?)",
        (callback.from_user.id, data["school"], data["subject"], data["topic"], data["price"])
    )
    db.commit()
    await state.clear()

    await callback.message.edit_text("✅ Заявка успешно сохранена!")
    await callback.message.answer("📋 Главное меню:", reply_markup=student_main_kb)

@student_dp.callback_query(F.data == "confirm_edit")
async def confirm_edit(callback: CallbackQuery, state: FSMContext):
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🏫 Школа", callback_data="edit_field_school")],
            [InlineKeyboardButton(text="📖 Предмет", callback_data="edit_field_subject")],
            [InlineKeyboardButton(text="📝 Тема", callback_data="edit_field_topic")],
            [InlineKeyboardButton(text="💰 Цена", callback_data="edit_field_price")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_confirm")]
        ]
    )
    await callback.message.edit_text("✏️ Что хотите изменить?", reply_markup=keyboard)
    await state.set_state(NewRequest.editing_field)

@student_dp.callback_query(F.data.startswith("edit_field_"))
async def edit_field(callback: CallbackQuery, state: FSMContext):
    field = callback.data.split("_")[2]
    if field == "school":
        await callback.message.answer("🏫 Выберите новую школу:", reply_markup=get_school_kb())
        await state.set_state(NewRequest.choosing_school)
    elif field == "subject":
        await callback.message.answer("📖 Введите новый предмет:", reply_markup=ReplyKeyboardRemove())
        await state.set_state(NewRequest.entering_subject)
    elif field == "topic":
        await callback.message.answer("📝 Введите новую тему:", reply_markup=ReplyKeyboardRemove())
        await state.set_state(NewRequest.entering_topic)
    elif field == "price":
        await callback.message.answer("💰 Введите новую цену:", reply_markup=ReplyKeyboardRemove())
        await state.set_state(NewRequest.entering_price)

@student_dp.callback_query(F.data == "back_to_confirm")
async def back_to_confirm(callback: CallbackQuery, state: FSMContext):
    await send_confirmation(callback, state)

@student_dp.callback_query(F.data == "confirm_cancel")
async def confirm_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("❌ Создание заявки отменено.")
    await callback.message.answer("Выберите действие:", reply_markup=student_main_kb)

# === МОИ ЗАЯВКИ ===
@student_dp.message(F.text == "📋 Мои заявки")
async def my_requests(message: Message):
    cursor.execute("SELECT * FROM requests WHERE student_id = ?", (message.from_user.id,))
    rows = cursor.fetchall()
    if not rows:
        await message.answer("❌ У вас пока нет заявок.")
        return

    for r in rows:
        text = (
            f"📌 ID: {r[0]}\n"
            f"🏫 {r[2]}\n"
            f"📖 {r[3]}\n"
            f"📝 {r[4]}\n"
            f"💰 {r[5]} тг"
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🔄 Изменить", callback_data=f"edit_{r[0]}"),
                 InlineKeyboardButton(text="❌ Удалить", callback_data=f"delete_{r[0]}")]
            ]
        )
        await message.answer(text, reply_markup=keyboard)

# === УДАЛЕНИЕ/РЕДАКТИРОВАНИЕ ЗАЯВКИ ===
@student_dp.callback_query(F.data.startswith("delete_"))
async def delete_request(callback: CallbackQuery):
    req_id = int(callback.data.split("_")[1])
    cursor.execute("SELECT * FROM requests WHERE id = ? AND student_id = ?", (req_id, callback.from_user.id))
    row = cursor.fetchone()

    if not row:
        await callback.answer("❌ Заявка не найдена или не принадлежит вам.", show_alert=True)
        return

    cursor.execute("DELETE FROM requests WHERE id = ?", (req_id,))
    db.commit()

    await callback.message.edit_text(f"✅ Заявка ID {req_id} удалена.")
    await callback.answer("Заявка удалена!")

# === НОВАЯ ФУНКЦИЯ: ОТВЕТ НА ПРЕДЛОЖЕНИЯ ТЬЮТОРОВ ===
@student_dp.callback_query(F.data.startswith("accept_offer_"))
async def accept_offer(callback: CallbackQuery):
    # ожидаем формат: accept_offer_{req_id}_{price}_{tutor_id}
    parts = callback.data.split("_", 4)
    # parts -> ['accept','offer','{req}','{price}','{tutor}']
    if len(parts) < 5:
        await callback.answer("Неправильный формат данных.", show_alert=True)
        return
    _, _, req_id_s, price_s, tutor_id_s = parts
    try:
        req_id = int(req_id_s)
        price = int(price_s)
        tutor_id = int(tutor_id_s)
    except:
        await callback.answer("Неправильные данные.", show_alert=True)
        return

    # переносим заявку в активные заказы (удаляем из requests, сохраняем active_orders)
    cursor.execute("SELECT student_id FROM requests WHERE id=?", (req_id,))
    row = cursor.fetchone()
    student_id = callback.from_user.id
    if row:
        student_id = row[0]

    cursor.execute("DELETE FROM requests WHERE id=?", (req_id,))
    cursor.execute("INSERT OR REPLACE INTO active_orders (req_id, tutor_id, price, student_id) VALUES (?, ?, ?, ?)",
                   (req_id, tutor_id, price, student_id))
    db.commit()

    await callback.message.edit_text(f"✅ Вы приняли предложение {price} тг по заявке ID {req_id}.\n⏳ Ожидайте завершения урока.")
    try:
        # кнопки: завершить урок + связаться со студентом
        tutor_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="📅 Ввести детали урока", callback_data=f"set_lesson_{req_id}")],
                [InlineKeyboardButton(text="📨 Написать студенту", callback_data=f"contact_student:{student_id}")]
            ]
        )


        await tutor_bot.send_message(
            int(tutor_id),
            f"🎉 Студент согласился на ваше предложение {price} тг (заявка ID {req_id}).\n\n"
            f"Чтобы договориться о месте и времени — нажмите «Написать студенту».",
            reply_markup=tutor_keyboard
        )

    except Exception:
        # если отправка не удалась — просто игнорируем
        pass
    # === После принятия предложения студентом ===

    # Отправляем студенту кнопку для связи с тьютором
    contact_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📞 Связаться с тьютором", callback_data=f"contact_tutor_{tutor_id}")]
        ]
    )

    await callback.message.answer(
        "🎓 Урок подтверждён!\nТеперь вы можете связаться с вашим тьютором для уточнения деталей:",
        reply_markup=contact_keyboard
    )

@student_dp.callback_query(F.data.startswith("rate_"))
async def rate_tutor(callback: CallbackQuery):
    _, tutor_id, stars = callback.data.split("_")
    tutor_id = int(tutor_id)
    stars = int(stars)
    student_id = callback.from_user.id

    # сохраняем в таблицу ratings
    cursor.execute(
        "INSERT INTO ratings (tutor_id, student_id, rating) VALUES (?, ?, ?)",
        (tutor_id, student_id, stars)
    )
    db.commit()

    # пересчитываем средний рейтинг
    cursor.execute("SELECT SUM(rating) FROM ratings WHERE tutor_id=?", (tutor_id,))
    sum_rating = round(cursor.fetchone()[0], 2)
    cursor.execute("SELECT COUNT(rating) FROM ratings WHERE tutor_id=?", (tutor_id,))
    num_rating = cursor.fetchone() [0]
    avg_rating= (sum_rating+5)/(num_rating+1)    
    cursor.execute("UPDATE tutors SET rating=? WHERE id=?", (avg_rating, tutor_id))
    db.commit()

    await callback.message.edit_text(f"✅ Спасибо! Ваша оценка {stars}⭐ сохранена.\n"
                                     f"📈 Средний рейтинг тьютора теперь {avg_rating}⭐.")


@student_dp.callback_query(F.data.startswith("contact_tutor_"))
async def contact_tutor(callback: CallbackQuery):
    tutor_id = int(callback.data.split("_")[2])

    try:
        # Отправляем студенту контакт тьютора
        await callback.message.answer(
            f"📱 Вы можете связаться с тьютором через Telegram: "
            f"<a href='tg://user?id={tutor_id}'>нажмите сюда</a>"
        )

        # Уведомляем тьютора
        await tutor_bot.send_message(
            tutor_id,
            f"👨‍🎓 Студент @{callback.from_user.username or callback.from_user.id} хочет с вами связаться по уроку."
        )

    except Exception as e:
        await callback.message.answer("⚠️ Не удалось отправить контакт тьютора.")
        print("Ошибка при отправке контакта:", e)

    await callback.answer()

@tutor_dp.callback_query(F.data.startswith("contact_student:"))
async def contact_student(callback: CallbackQuery):
    student_id = int(callback.data.split(":")[1])
    tutor_id = callback.from_user.id

    if callback.from_user.username:
        text = f"👨‍🏫 Репетитор готов связаться с вами.\n👉 https://t.me/{callback.from_user.username}"
    else:
        text = f"👨‍🏫 Репетитор готов связаться с вами.\nЕго Telegram ID: {tutor_id}"

    await student_bot.send_message(student_id, text)
    await callback.answer("Студент получил ваши контакты!")

@student_dp.callback_query(F.data.startswith("reject_offer_"))
async def reject_offer(callback: CallbackQuery):
    parts = callback.data.split("_", 4)
    if len(parts) < 5:
        await callback.answer("Неправильный формат данных.", show_alert=True)
        return
    _, _, req_id_s, price_s, tutor_id_s = parts
    try:
        req_id = int(req_id_s)
        price = int(price_s)
        tutor_id = int(tutor_id_s)
    except:
        await callback.answer("Неправильные данные.", show_alert=True)
        return

    await callback.message.edit_text(f"❌ Вы отклонили предложение {price} тг по заявке ID {req_id}.")
    try:
        await tutor_bot.send_message(int(tutor_id), f"🚫 Студент отклонил ваше предложение {price} тг (заявка ID {req_id}).")
    except:
        pass

# ====================== ТЬЮТОР ======================
class OfferForm(StatesGroup):
    entering_price = State()

tutor_main_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="📋 Все заявки")],
        [KeyboardButton(text="🏫 Фильтр по школе")],
        [KeyboardButton(text="⭐ Мой рейтинг")],
        [KeyboardButton(text="📆 Мои заказы"),KeyboardButton(text="📜 История заказов")]  # добавлена кнопка баланса
    ],
    resize_keyboard=True
)

@tutor_dp.message(Command("start"))
async def start_tutor(message: Message, state: FSMContext):
    tutor_id = message.from_user.id

    # Проверяем, есть ли тьютор в таблице tutors
    cursor.execute("SELECT name FROM tutors WHERE id=?", (tutor_id,))
    tutor = cursor.fetchone()

    if tutor:
        # Уже зарегистрирован — открываем меню
        await message.answer(
            f"👋 С возвращением, {tutor[0]}!",
            reply_markup=tutor_main_kb
        )
    else:
        # Новый тьютор — просим имя
        await message.answer("👋 Добро пожаловать! Введите ваше имя:")
        await state.set_state(TutorRegister.waiting_for_name)


@tutor_dp.message(TutorRegister.waiting_for_name)
async def process_tutor_name(message: Message, state: FSMContext):
    tutor_id = message.from_user.id
    name = message.text.strip()

    # Добавляем тьютора в таблицу с рейтингом 5
    cursor.execute("INSERT INTO tutors (id, name, rating) VALUES (?, ?, ?)", (tutor_id, name, 5))
    db.commit()

    await state.clear()

    await message.answer(
        f"✅ Регистрация завершена!\nДобро пожаловать, {name}!",
        reply_markup=tutor_main_kb
    )

# === ВСЕ ЗАЯВКИ ===
@tutor_dp.message(F.text == "📋 Все заявки")
async def all_requests(message: Message):
    cursor.execute("SELECT * FROM requests")
    rows = cursor.fetchall()
    if not rows:
        await message.answer("❌ Заявок пока нет.")
        return

    for r in rows:
        text = (
            f"📌 ID: {r[0]}\n"
            f"🏫 {r[2]}\n"
            f"📖 {r[3]}\n"
            f"📝 {r[4]}\n"
            f"💰 {r[5]} тг"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Согласен на цену студента", callback_data=f"accept_student_price_{r[0]}")],
            [InlineKeyboardButton(text="✏ Предложить свою цену", callback_data=f"accept_{r[0]}")]
        ])

        await message.answer(text, reply_markup=kb)
# === МОИ ЗАКАЗЫ ===
@tutor_dp.message(F.text == "📆 Мои заказы")
async def show_my_lessons(message: Message):
    tutor_id = message.from_user.id

    cursor.execute("SELECT id, date, time, place,price, status, req_id FROM lessons WHERE tutor_id=?", (tutor_id,))
    lessons = cursor.fetchall()
    cursor.execute("SELECT COUNT(*) FROM lessons WHERE status = 'scheduled'")
    scheduled = cursor.fetchone()[0]
    if scheduled==0:
        await message.answer("📭 У вас пока нет запланированных занятий.", reply_markup=tutor_main_kb)
        return

    for lesson_id, date, time, place,price, status, req_id in lessons:
        emoji = "✅" if status == "finished" else "📅"
        kb = None

        if status != "finished":
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✅ Завершить урок", callback_data=f"finish_lesson_custom_{lesson_id}_{req_id}")]
            ])

            await message.answer(
                f"{emoji} <b>Занятие ID {lesson_id}</b>\n"
                f"📅 {date}, ⏰ {time}\n"
                f"📍 {place}\n"
                f"💰 Цена:{price}\n"
                f"Статус: {status}",
                reply_markup=kb
            )

@tutor_dp.message(F.text == "📜 История заказов")
async def show_my_lessons(message: Message):
    tutor_id = message.from_user.id

    cursor.execute("SELECT id, date, time, place, status, price FROM lessons WHERE tutor_id=?", (tutor_id,))
    lessons = cursor.fetchall()

    if not lessons:
        await message.answer("📭 У вас нет завершённых занятий.", reply_markup=tutor_main_kb)
        return

    for lesson_id, date, time, place, status, price in lessons:
        emoji = "✅" if status == "finished" else "📅"
        if price is None:
            price = 0

        await message.answer(
            f"{emoji} <b>Занятие ID {lesson_id}</b>\n"
            f"📅 {date}, ⏰ {time}\n"
            f"📍 {place}\n"
            f"💰 Заработок: {price}₸\n",
            parse_mode="HTML"
        )

@tutor_dp.message(F.text == "⭐ Мой рейтинг")
async def show_tutor_rating(message: Message):
    tutor_id = message.from_user.id
    cursor.execute("SELECT rating FROM tutors WHERE id=?", (tutor_id,))
    rating = cursor.fetchone()
    rating = rating[0] if rating and rating[0] else 5
    await message.answer(f"⭐ Ваш текущий рейтинг: <b>{rating:.2f}</b>")


# === Завершение урока через меню ===
@tutor_dp.callback_query(F.data.startswith("finish_lesson_custom_"))
async def finish_custom_lesson(callback: CallbackQuery):
    parts = callback.data.split("_")
    lesson_id = int(parts[3])
    req_id = int(parts[4])

    # отмечаем завершение
    cursor.execute("UPDATE lessons SET status='finished' WHERE id=?", (lesson_id,))
    db.commit()

    # снимаем комиссию
    cursor.execute("SELECT tutor_id, price, student_id FROM active_orders WHERE req_id=?", (req_id,))
    row = cursor.fetchone()
    if row:
        tutor_id, price, student_id = row
        cursor.execute("DELETE FROM active_orders WHERE req_id=?", (req_id,))
        db.commit()
        await student_bot.send_message(student_id, f"📚 Ваш урок по заявке ID {req_id} завершён.")
        rating_kb = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="1⭐", callback_data=f"_{tutor_id}_1"),
                InlineKeyboardButton(text="2⭐", callback_data=f"rate_{tutor_id}_2"),
                InlineKeyboardButton(text="3⭐", callback_data=f"rate_{tutor_id}_3"),
                InlineKeyboardButton(text="4⭐", callback_data=f"rate_{tutor_id}_4"),
                InlineKeyboardButton(text="5⭐", callback_data=f"rate_{tutor_id}_5"),
            ]
        ])

        await student_bot.send_message(
            student_id,
            f"📊 Оцените занятие с тьютором (ID {tutor_id}):",
            reply_markup=rating_kb
        )

    else:
        tutor_id = callback.from_user.id

    await callback.message.edit_text(
        f"✅ Урок ID {lesson_id} завершён."
    )

    await callback.answer("Урок завершён.")

# === ТУТОР ПРЕДЛАГАЕТ ЦЕНУ ===
@tutor_dp.callback_query(F.data.regexp(r"^accept_\d+$"))
async def accept_request(callback: CallbackQuery, state: FSMContext):
    tutor_id = callback.from_user.id

    cursor.execute("SELECT req_id FROM active_orders WHERE tutor_id=?", (tutor_id,))
    row = cursor.fetchone()

    req_id = int(callback.data.split("_")[1])
    await state.update_data(req_id=req_id, tutor_id=callback.from_user.id)
    await state.set_state(OfferForm.entering_price)
    await callback.message.answer("💰 Введите вашу цену за этот заказ:")
    await callback.answer()


@tutor_dp.message(OfferForm.entering_price)
async def save_offer(message: Message, state: FSMContext):
    try:
        price = int(message.text)
    except ValueError:
        await message.answer("❌ Введите число!")
        return

    data = await state.get_data()
    req_id = data["req_id"]
    tutor_id = data["tutor_id"]

    cursor.execute("INSERT INTO offers (request_id, tutor_id, price) VALUES (?, ?, ?)", (req_id, tutor_id, price))
    db.commit()

    cursor.execute("SELECT student_id FROM requests WHERE id=?", (req_id,))
    row = cursor.fetchone()
    cursor.execute("SELECT name, rating FROM tutors WHERE id=?", (tutor_id,))
    name, rating = cursor.fetchone()

    if row:
        student_id = row[0]
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="✅ Принять", callback_data=f"accept_offer_{req_id}_{price}_{tutor_id}")],
                [InlineKeyboardButton(text="❌ Отклонить", callback_data=f"reject_offer_{req_id}_{price}_{tutor_id}")]
            ]
        )
        try:
            await student_bot.send_message(
                student_id,
                f"📩 Новое предложение по вашей заявке (ID {req_id}):\n\n"
                f"💸 Цена: {price} тг\n"
                f"{name}\n⭐ Рейтинг: {rating}\n\n"
                "Вы можете принять или отклонить предложение ниже ⬇️",
                reply_markup=keyboard
            )
        except Exception:
            await message.answer("⚠️ Не удалось отправить уведомление студенту.")

    await message.answer(f"✅ Ваша заявка на ID {req_id} с ценой {price} тг отправлена студенту!", reply_markup=tutor_main_kb)
    await state.clear()


# === НОВОЕ: Согласие на цену студента ===
@tutor_dp.callback_query(F.data.startswith("accept_student_price_"))
async def accept_student_price(callback: CallbackQuery):
    tutor_id = callback.from_user.id
    req_id = int(callback.data.split("_")[-1])

    cursor.execute("SELECT req_id FROM active_orders WHERE tutor_id=?", (tutor_id,))
    '''if cursor.fetchone():
        await callback.answer("⛔ У вас уже есть активный урок. Завершите его, прежде чем брать новый.", show_alert=True)
        return

    if get_balance(tutor_id) < 0:
        await callback.answer("❌ У вас отрицательный баланс! Пополните его, чтобы брать заказы.", show_alert=True)
        return
'''
    cursor.execute("SELECT student_id, price FROM requests WHERE id=?", (req_id,))
    row = cursor.fetchone()
    cursor.execute("SELECT topic FROM requests WHERE id=?",(req_id,))
    topic=cursor.fetchone()
    cursor.execute("SELECT name, rating FROM tutors WHERE id=?", (tutor_id,))
    name, rating = cursor.fetchone()
    if not row:
        await callback.answer("❌ Заявка не найдена.", show_alert=True)
        return

    student_id, price = row

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Принять", callback_data=f"accept_offer_{req_id}_{price}_{tutor_id}")],
        [InlineKeyboardButton(text="❌ Отклонить", callback_data=f"reject_offer_{req_id}_{price}_{tutor_id}")]
    ])

    await student_bot.send_message(
        student_id,
        f"📢 По вашей заявке ( {topic[0]}) поступило предложение!\n"
        f"👨‍🏫 {name}\n⭐ Рейтинг: {rating}\n"
        f"💸 Цена: {price} тг (ваша цена)\n\n"
        "Вы можете принять или отклонить предложение ниже ⬇️",
        reply_markup=keyboard
    )

    await callback.answer("✅ Вы согласились на цену студента. Ждём его решение.")


@tutor_dp.callback_query(F.data.startswith("set_lesson_"))
async def set_lesson(callback: CallbackQuery, state: FSMContext):
    req_id = int(callback.data.split("_")[2])
    await state.update_data(req_id=req_id)
    await callback.message.answer("📅 Введите дату занятия (например, 10 октября):")
    await state.set_state(LessonDetails.waiting_for_date)
    await callback.answer()

@tutor_dp.message(LessonDetails.waiting_for_date)
async def get_date(message: Message, state: FSMContext):
    await state.update_data(date=message.text)
    await message.answer("⏰ Теперь введите время (например, 15:00):")
    await state.set_state(LessonDetails.waiting_for_time)

@tutor_dp.message(LessonDetails.waiting_for_time)
async def get_time(message: Message, state: FSMContext):
    await state.update_data(time=message.text)
    await message.answer("📍 Теперь укажите место (например, онлайн или улица Абая, 10):")
    await state.set_state(LessonDetails.waiting_for_place)

@tutor_dp.message(LessonDetails.waiting_for_place)
async def get_place(message: Message, state: FSMContext):
    data = await state.get_data()
    req_id = data["req_id"]
    date = data["date"]
    time = data["time"]
    place = message.text
    tutor_id = message.from_user.id

    # Берём цену и ID студента
    cursor.execute("SELECT price, student_id FROM active_orders WHERE req_id=?", (req_id,))
    order = cursor.fetchone()
    if not order:
        await message.answer("❌ Ошибка: не удалось найти цену заказа.")
        return

    price, student_id = order

    # Сохраняем урок с ценой
    cursor.execute("""
        INSERT INTO lessons (tutor_id, student_id, req_id, date, time, place, status, price)
        VALUES (?, ?, ?, ?, ?, ?, 'scheduled', ?)
    """, (tutor_id, student_id, req_id, date, time, place, price))
    db.commit()

    # ✅ Отправляем уведомление студенту
    try:
        await student_bot.send_message(
            student_id,
            f"📚 Ваш урок запланирован!\n\n"
            f"📅 Дата: {date}\n"
            f"⏰ Время: {time}\n"
            f"📍 Место: {place}\n"
            f"💰 Цена: {price}₸"
        )
    except Exception as e:
        print("Ошибка при уведомлении студента:", e)

    await message.answer(
        f"✅ Занятие сохранено и студент уведомлён!\n\n"
        f"📅 {date}\n⏰ {time}\n📍 {place}\n💰 {price}₸"
    )
    await state.clear()


# === ФИЛЬТРЫ ===
# === ФИЛЬТР ПО ШКОЛЕ ===
@tutor_dp.message(F.text == "🏫 Фильтр по школе")
async def filter_school_list(message: Message):
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=s, callback_data=f"school_{i}")]
            for i, s in enumerate(SCHOOLS)
        ]
    )
    await message.answer("🏫 Выберите школу:", reply_markup=keyboard)


@tutor_dp.callback_query(F.data.startswith("school_"))
async def filter_school_callback(callback: CallbackQuery):
    index = int(callback.data.split("_")[1])
    school_name = SCHOOLS[index]

    cursor.execute("SELECT * FROM requests WHERE school = ?", (school_name,))
    rows = cursor.fetchall()

    if not rows:
        await callback.message.answer(f"❌ Заявок по школе «{school_name}» нет.")
    else:
        for r in rows:
            text = (
                f"📌 ID: {r[0]}\n"
                f"🏫 {r[2]}\n"
                f"📖 {r[3]}\n"
                f"📝 {r[4]}\n"
                f"💰 {r[5]} тг"
            )
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✅ Согласен на цену студента", callback_data=f"accept_student_price_{r[0]}")],
                [InlineKeyboardButton(text="✏ Предложить свою цену", callback_data=f"accept_{r[0]}")]
            ])
            await callback.message.answer(text, reply_markup=kb)

    await callback.answer()



# === ФИЛЬТР ПО ПРЕДМЕТУ ===
@tutor_dp.message(lambda m: m.text and not m.text.startswith("/") and not m.text.isdigit())
async def catch_subject(message: Message):
    subject_name = message.text.strip()

    cursor.execute("SELECT * FROM requests WHERE subject LIKE ?", (f"%{subject_name}%",))
    rows = cursor.fetchall()

    if not rows:
        await message.answer(f"❌ Заявок по предмету «{subject_name}» нет.")
    else:
        for r in rows:
            text = (
                f"📌 ID: {r[0]}\n"
                f"🏫 {r[2]}\n"
                f"📖 {r[3]}\n"
                f"📝 {r[4]}\n"
                f"💰 {r[5]} тг"
            )
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✅ Согласен на цену студента", callback_data=f"accept_student_price_{r[0]}")],
                [InlineKeyboardButton(text="✏ Предложить свою цену", callback_data=f"accept_{r[0]}")]
            ])
            await message.answer(text, reply_markup=kb)

# === NEW: Завершение урока тьютором (списание 10% комиссии) ===
@tutor_dp.callback_query(F.data.startswith("finish_lesson_"))
async def finish_lesson(callback: CallbackQuery):
    # ожидаем формат: finish_lesson_{req_id}
    parts = callback.data.split("_", 2)
    if len(parts) < 3:
        await callback.answer("Неправильный формат.", show_alert=True)
        return
    req_id_s = parts[2]
    try:
        req_id = int(req_id_s)
    except:
        await callback.answer("Неправильный ID.", show_alert=True)
        return

    # 🔹 убираем кнопку сразу, чтобы нельзя было нажать повторно
    await callback.message.edit_reply_markup(reply_markup=None)

    cursor.execute("SELECT tutor_id, price, student_id FROM active_orders WHERE req_id=?", (req_id,))
    row = cursor.fetchone()
    if not row:
        await callback.answer("❌ Урок не найден или уже завершён.", show_alert=True)
        return

    tutor_id, price, student_id = row

    cursor.execute("DELETE FROM active_orders WHERE req_id=?", (req_id,))
    db.commit()

    await callback.message.edit_text(
        f"✅ Урок завершён.\n💸 " 
    )
    try:
        await student_bot.send_message(student_id, f"📚 Ваш урок по заявке ID {req_id} завершён.")
    except:
        pass




# === ЗАПУСК ОБОИХ БОТОВ ===
async def main():
    await asyncio.gather(
        student_dp.start_polling(student_bot),
        tutor_dp.start_polling(tutor_bot)
    )

if __name__ == "__main__":
    asyncio.run(main())