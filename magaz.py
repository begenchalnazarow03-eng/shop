import os
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import Message, CallbackQuery, FSInputFile, InputMediaPhoto
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
import sqlite3
import asyncio

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Инициализация бота и диспетчера
bot = Bot(token="8459652677:AAHLXB85EjGKy1ilo4aQ2hrQoHDwYX9elYo")
dp = Dispatcher()

# Подключение к БД
conn = sqlite3.connect('shop_bot.db', check_same_thread=False)
cursor = conn.cursor()


# Создание таблиц
def create_tables():
    cursor.execute('''CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        balance REAL DEFAULT 0
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        description TEXT,
        price REAL,
        quantity INTEGER,
        photo_id TEXT,
        category_id INTEGER,
        FOREIGN KEY (category_id) REFERENCES categories(id)
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS purchases (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        item_id INTEGER,
        username TEXT,
        status TEXT DEFAULT 'pending',
        message_ids TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        amount REAL,
        status TEXT DEFAULT 'pending',
        message_ids TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS admins (
        user_id INTEGER PRIMARY KEY
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS support_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        admin_message_ids TEXT
    )''')

    conn.commit()


create_tables()

# Добавление начального админа
try:
    cursor.execute("INSERT OR IGNORE INTO admins (user_id) VALUES (?)", (7199252749,))
    cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                   ('payment_details', 'Töleg üçin maglumatlar şu ýerde bolup biler'))
    conn.commit()
except Exception as e:
    logger.error(f"Error initializing admin: {e}")


# Состояния FSM
class UserStates(StatesGroup):
    waiting_for_amount = State()
    waiting_for_payment_proof = State()
    support_request = State()
    entering_username = State()


class AdminStates(StatesGroup):
    add_item_name = State()
    add_item_description = State()
    add_item_price = State()
    add_item_quantity = State()
    add_item_photo = State()
    edit_item_select = State()
    edit_item_field = State()
    edit_item_value = State()
    delete_item = State()
    add_admin = State()
    remove_admin = State()
    set_payment_details = State()
    send_message = State()
    deposit_user = State()
    deposit_amount = State()
    withdraw_user = State()
    withdraw_amount = State()
    set_reviews_channel = State()
    view_confirmation = State()
    view_purchase_confirmation = State()
    add_category = State()
    delete_category = State()
    add_item_category = State()
    support_reply = State()


# Клавиатуры
def main_menu_kb(is_admin=False):
    builder = ReplyKeyboardBuilder()
    builder.row(
        types.KeyboardButton(text="🛒 Harytlar"),
        types.KeyboardButton(text="👤 Profil")
    )
    builder.row(
        types.KeyboardButton(text="💳 Balans ýükle"),
        types.KeyboardButton(text="🛟 Goldaw")
    )
    builder.row(
        types.KeyboardButton(text="⭐️ Teswirler"),
        types.KeyboardButton(text="ℹ️ Bot barada")
    )
    if is_admin:
        builder.row(types.KeyboardButton(text="👑 Admin panel"))
    return builder.as_markup(resize_keyboard=True)


def cancel_kb():
    builder = ReplyKeyboardBuilder()
    builder.add(types.KeyboardButton(text="❌ Ýatyrmak"))
    return builder.as_markup(resize_keyboard=True)


def back_to_admin_kb():
    builder = InlineKeyboardBuilder()
    builder.add(types.InlineKeyboardButton(
        text="🔙 Yza",
        callback_data="admin_back"
    ))
    return builder.as_markup()


def admin_menu_kb():
    builder = InlineKeyboardBuilder()
    builder.add(types.InlineKeyboardButton(
        text="➕ Haryt goşmak",
        callback_data="add_item"
    ))
    builder.add(types.InlineKeyboardButton(
        text="✏️ Harydy üýtgetmek",
        callback_data="edit_item"
    ))
    builder.add(types.InlineKeyboardButton(
        text="🗑 Harydy pozmak",
        callback_data="delete_item"
    ))
    builder.add(types.InlineKeyboardButton(
        text="📁 Kategoriýa goşmak",
        callback_data="add_category"
    ))
    builder.add(types.InlineKeyboardButton(
        text="🗑 Kategoriýa pozmak",
        callback_data="delete_category"
    ))
    builder.add(types.InlineKeyboardButton(
        text="👤 Admin goşmak",
        callback_data="add_admin"
    ))
    builder.add(types.InlineKeyboardButton(
        text="👤 Adminden aýyrmak",
        callback_data="remove_admin"
    ))
    builder.add(types.InlineKeyboardButton(
        text="💳 Töleg rekwizidi",
        callback_data="set_payment_details"
    ))
    builder.add(types.InlineKeyboardButton(
        text="📢 Habar ibermek",
        callback_data="send_message"
    ))
    builder.add(types.InlineKeyboardButton(
        text="⬆️ Balans ýükle",
        callback_data="deposit_balance"
    ))
    builder.add(types.InlineKeyboardButton(
        text="⬇️ Balansdan aýyrmak",
        callback_data="withdraw_balance"
    ))
    builder.add(types.InlineKeyboardButton(
        text="⭐️ Teswir kanaly",
        callback_data="set_reviews_channel"
    ))
    builder.add(types.InlineKeyboardButton(
        text="✅ Tassyklamalar",
        callback_data="view_confirmation"
    ))
    builder.adjust(1)
    return builder.as_markup()


def confirm_kb(operation_id, operation_type):
    builder = InlineKeyboardBuilder()
    builder.add(types.InlineKeyboardButton(
        text="✅ Tassykla",
        callback_data=f"confirm_{operation_type}_{operation_id}"
    ))
    builder.add(types.InlineKeyboardButton(
        text="❌ Ýatyrmak",
        callback_data=f"reject_{operation_type}_{operation_id}"
    ))
    return builder.as_markup()


def answer_kb(user_id, message_id):
    builder = InlineKeyboardBuilder()
    builder.add(types.InlineKeyboardButton(
        text="✉️ Jogap bermek",
        callback_data=f"answer_{user_id}_{message_id}"
    ))
    return builder.as_markup()


def categories_kb():
    cursor.execute("SELECT id, name FROM categories")
    categories = cursor.fetchall()

    builder = InlineKeyboardBuilder()
    for cat_id, name in categories:
        builder.add(types.InlineKeyboardButton(
            text=name,
            callback_data=f"category_{cat_id}"
        ))
    builder.add(types.InlineKeyboardButton(
        text="🔙 Yza",
        callback_data="admin_back"
    ))
    builder.adjust(1)
    return builder.as_markup()


def items_kb(category_id=None):
    if category_id:
        cursor.execute("SELECT id, name FROM items WHERE category_id = ? AND quantity > 0", (category_id,))
    else:
        cursor.execute("SELECT id, name FROM items WHERE quantity > 0")

    items = cursor.fetchall()

    builder = InlineKeyboardBuilder()
    for item_id, name in items:
        builder.add(types.InlineKeyboardButton(
            text=name,
            callback_data=f"item_{item_id}"
        ))
    builder.add(types.InlineKeyboardButton(
        text="🔙 Yza",
        callback_data="admin_back"
    ))
    builder.adjust(1)
    return builder.as_markup()


def delete_items_kb():
    cursor.execute("SELECT id, name FROM items")
    items = cursor.fetchall()

    builder = InlineKeyboardBuilder()
    for item_id, name in items:
        builder.add(types.InlineKeyboardButton(
            text=name,
            callback_data=f"del_item_{item_id}"
        ))
    builder.add(types.InlineKeyboardButton(
        text="🔙 Yza",
        callback_data="admin_back"
    ))
    builder.adjust(1)
    return builder.as_markup()


def item_fields_kb():
    builder = InlineKeyboardBuilder()
    builder.add(types.InlineKeyboardButton(
        text="Ady",
        callback_data="field_name"
    ))
    builder.add(types.InlineKeyboardButton(
        text="Haryt hakda",
        callback_data="field_description"
    ))
    builder.add(types.InlineKeyboardButton(
        text="Bahasy",
        callback_data="field_price"
    ))
    builder.add(types.InlineKeyboardButton(
        text="Sany",
        callback_data="field_quantity"
    ))
    builder.add(types.InlineKeyboardButton(
        text="Surat",
        callback_data="field_photo"
    ))
    builder.add(types.InlineKeyboardButton(
        text="Kategoriýa",
        callback_data="field_category"
    ))
    builder.add(types.InlineKeyboardButton(
        text="🔙 Yza",
        callback_data="admin_back"
    ))
    builder.adjust(2)
    return builder.as_markup()


def confirmation_menu_kb():
    builder = InlineKeyboardBuilder()
    builder.add(types.InlineKeyboardButton(
        text="Töleg tassyklamalar",
        callback_data="view_payment_confirmation"
    ))
    builder.add(types.InlineKeyboardButton(
        text="Satyn alyş tassyklamalar",
        callback_data="view_purchase_confirmation"
    ))
    builder.add(types.InlineKeyboardButton(
        text="🔙 Yza",
        callback_data="admin_back"
    ))
    builder.adjust(1)
    return builder.as_markup()


# Проверка админа
async def is_admin(user_id):
    cursor.execute("SELECT * FROM admins WHERE user_id = ?", (user_id,))
    return cursor.fetchone() is not None


# Функция для удаления сообщений у админов
async def delete_admin_messages(message_ids_str):
    if not message_ids_str:
        return

    try:
        message_ids = message_ids_str.split(';')
        for msg_info in message_ids:
            if not msg_info:
                continue
            admin_id, message_id = msg_info.split(':')
            try:
                await bot.delete_message(chat_id=admin_id, message_id=message_id)
            except Exception as e:
                logger.error(f"Error deleting message: {e}")
    except Exception as e:
        logger.error(f"Error processing message_ids: {e}")


# Хендлеры пользователя
@dp.message(Command("start"))
async def cmd_start(message: Message):
    user = message.from_user
    # Добавляем пользователя в БД
    cursor.execute(
        "INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)",
        (user.id, user.username)
    )
    conn.commit()

    # Проверяем, является ли пользователь админом
    admin = await is_admin(user.id)

    # Приветственное сообщение с именем пользователя
    welcome_msg = (
        f"🌟 Salam, {user.first_name or 'myhmansy'}! 🌟\n\n"
        "🛍️ Dükanymyza hoş geldiňiz! Bu ýerde sanly önümleri aňsat we ygtybarly satyn alyp bilersiňiz. \n\n"
        "👉Önümlerimize göz aýlaň we sanly dünýäniň peýdalaryndan lezzet alyň. ✨"
    )

    # Загружаем фото для главной страницы
    try:
        main_photo = FSInputFile("main_photo.jpg")
        await message.answer_photo(
            main_photo,
            caption=welcome_msg,
            reply_markup=main_menu_kb(admin)
        )
    except:
        await message.answer(
            welcome_msg,
            reply_markup=main_menu_kb(admin)
        )


@dp.message(F.text == "ℹ️ Bot barada")
async def about_bot(message: Message):
    about_text = (
        "🤖 Bot barada maglumat:\n\n"
        "Bu bot size internet dükan üsti bilen söwda etmäge mümkinçilik berýär.\n\n"
        "Botyň işleýişi:\n"
        "✅ Harytlary görmek\n"
        "✅ Balansyňyzy ýüklemek\n"
        "✅ Harytlary satyn almak\n"
        "✅ Adminler bilen habarlaşmak\n\n"
        "Bot 24/7 işleýär we elýeterlidir. Soraglaryňyz bolsa goldaw bölümüne ýazyp bilersiňiz."
        "Bu bot @Old_supra77 ve @Mami_halal tarapyndan doredildi. Sizede seyle botlar gerek bolsa habarlasyp bilersiniz"
    )
    await message.answer(about_text)


@dp.message(F.text == "❌ Ýatyrmak")
async def cancel_handler(message: Message, state: FSMContext):
    await state.clear()
    admin = await is_admin(message.from_user.id)
    await message.answer(
        "Hereket ýatyryldy",
        reply_markup=main_menu_kb(admin)
    )


@dp.message(F.text == "👑 Admin panel")
async def admin_panel(message: Message):
    if not await is_admin(message.from_user.id):
        await message.answer("❌ Giriş gadagan edildi")
        return

    await message.answer(
        "👑 Admin panel:",
        reply_markup=admin_menu_kb()
    )


@dp.message(F.text == "🛒 Harytlar")
async def show_categories(message: Message):
    cursor.execute("SELECT id, name FROM categories")
    categories = cursor.fetchall()

    if not categories:
        await message.answer("😢 Kategoriýalar ýok")
        return

    builder = InlineKeyboardBuilder()
    for cat in categories:
        cat_id, name = cat
        builder.add(types.InlineKeyboardButton(
            text=name,
            callback_data=f"user_category_{cat_id}"
        ))
    builder.adjust(1)

    await message.answer(
        "Kategoriýalary saýlaň:",
        reply_markup=builder.as_markup()
    )


@dp.callback_query(F.data.startswith("user_category_"))
async def show_category_items(callback: CallbackQuery):
    cat_id = callback.data.split("_")[2]
    cursor.execute("SELECT id, name FROM items WHERE category_id = ? AND quantity > 0", (cat_id,))
    items = cursor.fetchall()

    if not items:
        await callback.answer("😢 Bu kategoriýada harytlar ýok")
        return

    builder = InlineKeyboardBuilder()
    for item in items:
        item_id, name = item
        builder.add(types.InlineKeyboardButton(
            text=name,
            callback_data=f"view_item_{item_id}"
        ))
    builder.adjust(1)

    await callback.message.edit_text(
        "Harytlary saýlaň:",
        reply_markup=builder.as_markup()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("view_item_"))
async def view_item(callback: CallbackQuery):
    item_id = callback.data.split("_")[2]
    cursor.execute("SELECT * FROM items WHERE id = ?", (item_id,))
    item = cursor.fetchone()

    if not item:
        await callback.answer("Haryt tapylmady")
        return

    item_id, name, description, price, quantity, photo_id, category_id = item

    caption = (
        f"🏷 {name}\n\n"
        f"📝 Haryt barada: {description}\n"
        f"💵 Bahasy: {price} TMT\n"
        f"📦 Harydyn: {quantity} mocberi"
    )

    builder = InlineKeyboardBuilder()
    builder.add(types.InlineKeyboardButton(
        text="🛒 Satyn almak",
        callback_data=f"buy_{item_id}"
    ))

    if photo_id:
        await callback.message.answer_photo(
            photo_id,
            caption=caption,
            reply_markup=builder.as_markup()
        )
    else:
        await callback.message.answer(
            caption,
            reply_markup=builder.as_markup()
        )
    await callback.answer()


@dp.callback_query(F.data.startswith("buy_"))
async def buy_item(callback: CallbackQuery, state: FSMContext):
    item_id = callback.data.split("_")[1]
    cursor.execute("SELECT * FROM items WHERE id = ?", (item_id,))
    item = cursor.fetchone()

    if not item:
        await callback.answer("Haryt tapylmady")
        return

    await callback.message.answer(
        "✏️ Harydy almak ulanyjy usernamenizi giriziň:",
        reply_markup=cancel_kb()
    )
    await state.set_state(UserStates.entering_username)
    await state.update_data(item_id=item_id)
    await callback.answer()


@dp.message(UserStates.entering_username)
async def process_username(message: Message, state: FSMContext):
    username = message.text.strip()
    data = await state.get_data()
    item_id = data["item_id"]

    cursor.execute("SELECT * FROM items WHERE id = ?", (item_id,))
    item = cursor.fetchone()

    if not item:
        await message.answer("Haryt tapylmady")
        await state.clear()
        return

    _, name, _, price, quantity, _, _ = item

    # Проверяем баланс
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (message.from_user.id,))
    user_balance = cursor.fetchone()[0]

    if user_balance < price:
        await message.answer("❌ Balansyňyzda ýeterlik pul ýok")
        await state.clear()
        return

    # Резервируем товар
    if quantity <= 0:
        await message.answer("❌ Bu haryt eýýäm gutardy")
        await state.clear()
        return

    # Создаем запись о покупке
    cursor.execute(
        "INSERT INTO purchases (user_id, item_id, username) VALUES (?, ?, ?)",
        (message.from_user.id, item_id, username)
    )
    conn.commit()
    purchase_id = cursor.lastrowid

    # Уменьшаем количество товара
    cursor.execute(
        "UPDATE items SET quantity = quantity - 1 WHERE id = ?",
        (item_id,)
    )
    conn.commit()

    # Уведомление админам
    admins = cursor.execute("SELECT user_id FROM admins").fetchall()
    message_ids = []
    for admin in admins:
        admin_id = admin[0]
        try:
            msg = await bot.send_message(
                admin_id,
                f"🛒 Täze satyn alyş!\n\n"
                f"Haryt: {name}\n"
                f"Satyn alyjy: @{username}\n"
                f"Satyn alyş ID: {purchase_id}",
                reply_markup=confirm_kb(purchase_id, 'purchase')
            )
            message_ids.append(f"{admin_id}:{msg.message_id}")
        except Exception as e:
            logger.error(f"Error sending to admin {admin_id}: {e}")

    # Сохраняем ID сообщений
    cursor.execute(
        "UPDATE purchases SET message_ids = ? WHERE id = ?",
        (';'.join(message_ids), purchase_id)
    )
    conn.commit()

    admin_status = await is_admin(message.from_user.id)
    await message.answer(
        "✅ Sargyt tayýar! Admin tassyklamasyna garaşyň",
        reply_markup=main_menu_kb(admin_status)
    )
    await state.clear()


@dp.message(F.text == "👤 Profil")
async def show_profile(message: Message):
    cursor.execute(
        "SELECT balance FROM users WHERE user_id = ?",
        (message.from_user.id,)
    )
    balance = cursor.fetchone()[0]

    admin_status = await is_admin(message.from_user.id)
    await message.answer(
        f"👤 Profiliňiz:\n\n"
        f"🆔 ID: {message.from_user.id}\n"
        f"👤 Ulanyjy ady: @{message.from_user.username}\n"
        f"💰 Balans: {balance} TMT",
        reply_markup=main_menu_kb(admin_status)
    )


@dp.message(F.text == "💳 Balans ýükle")
async def deposit_balance(message: Message, state: FSMContext):
    await message.answer(
        "💵 Ýüklemek üçin mukdary giriziň:",
        reply_markup=cancel_kb()
    )
    await state.set_state(UserStates.waiting_for_amount)


@dp.message(UserStates.waiting_for_amount)
async def process_amount(message: Message, state: FSMContext):
    try:
        amount = float(message.text)
        if amount <= 0:
            raise ValueError
    except:
        await message.answer("❌ Nädogry mukdar. 0-dan uly san giriziň")
        return

    # Получаем реквизиты
    cursor.execute(
        "SELECT value FROM settings WHERE key = 'payment_details'"
    )
    details = cursor.fetchone()

    if not details:
        await message.answer("❌ Töleg maglumatlary düzülmedik. Administratory ýüz tutuň")
        await state.clear()
        return

    await state.update_data(amount=amount)

    await message.answer(
        f"💳 Balansyňyzy {amount} TMT ýüklemek üçin gorkezilen tel nomere pul oklan:\n\n"
        f"{details[0]}\n\n"
        f"📤 Tölegden soň kwitansiýany skrin edip iberiň",
        reply_markup=cancel_kb()
    )
    await state.set_state(UserStates.waiting_for_payment_proof)


@dp.message(UserStates.waiting_for_payment_proof, F.photo)
async def process_payment_proof(message: Message, state: FSMContext):
    data = await state.get_data()
    amount = data["amount"]
    photo = message.photo[-1].file_id

    # Создаем запись о платеже
    cursor.execute(
        "INSERT INTO payments (user_id, amount) VALUES (?, ?)",
        (message.from_user.id, amount)
    )
    conn.commit()
    payment_id = cursor.lastrowid

    # Уведомление админам
    admins = cursor.execute("SELECT user_id FROM admins").fetchall()
    message_ids = []
    for admin in admins:
        admin_id = admin[0]
        try:
            msg = await bot.send_photo(
                admin_id,
                photo,
                caption=f"🆔 Töleg #{payment_id}\n"
                        f"👤 Ulanyjy: @{message.from_user.username}\n"
                        f"💵 Mukdar: {amount} TMT",
                reply_markup=confirm_kb(payment_id, 'payment')
            )
            message_ids.append(f"{admin_id}:{msg.message_id}")
        except Exception as e:
            logger.error(f"Error sending to admin {admin_id}: {e}")

    # Сохраняем ID сообщений
    cursor.execute(
        "UPDATE payments SET message_ids = ? WHERE id = ?",
        (';'.join(message_ids), payment_id)
    )
    conn.commit()

    admin_status = await is_admin(message.from_user.id)
    await message.answer(
        "✅ Kwitansiýa admina iberildi. Tassyklama garaşyň",
        reply_markup=main_menu_kb(admin_status)
    )
    await state.clear()


@dp.message(F.text == "🛟 Goldaw")
async def support(message: Message, state: FSMContext):
    await message.answer(
        "✍️ Soragynyzy beýan ediň:",
        reply_markup=cancel_kb()
    )
    await state.set_state(UserStates.support_request)


@dp.message(UserStates.support_request)
async def process_support(message: Message, state: FSMContext):
    # Сохраняем вопрос в базе
    cursor.execute(
        "INSERT INTO support_messages (user_id) VALUES (?)",
        (message.from_user.id,)
    )
    conn.commit()
    support_id = cursor.lastrowid

    # Уведомление админам
    admins = cursor.execute("SELECT user_id FROM admins").fetchall()
    message_ids = []
    for admin in admins:
        admin_id = admin[0]
        try:
            msg = await bot.send_message(
                admin_id,
                f"🆘 Täze goldaw soragy (#{support_id}):\n\n"
                f"👤 Ulanyjy: @{message.from_user.username}\n"
                f"✉️ Hat:\n{message.text}",
                reply_markup=answer_kb(message.from_user.id, support_id)
            )
            message_ids.append(f"{admin_id}:{msg.message_id}")
        except Exception as e:
            logger.error(f"Error sending to admin {admin_id}: {e}")

    # Сохраняем ID сообщений
    cursor.execute(
        "UPDATE support_messages SET admin_message_ids = ? WHERE id = ?",
        (';'.join(message_ids), support_id)
    )
    conn.commit()

    admin_status = await is_admin(message.from_user.id)
    await message.answer(
        "✅ Soragynyz admina iberildi. Jogap garaşyň",
        reply_markup=main_menu_kb(admin_status)
    )
    await state.clear()


@dp.message(F.text == "⭐️ Teswirler")
async def reviews(message: Message):
    # Получаем ссылку на канал из БД
    cursor.execute(
        "SELECT value FROM settings WHERE key = 'reviews_channel'"
    )
    channel = cursor.fetchone()

    if channel:
        channel_link = channel[0]
        await message.answer(
            "📢 Bizin teswirler:",
            reply_markup=InlineKeyboardBuilder().add(
                types.InlineKeyboardButton(
                    text="Teswire gitmek",
                    url=channel_link
                )
            ).as_markup()
        )
    else:
        await message.answer("❌ Teswir kanaly heniz düzülmedik")

    admin_status = await is_admin(message.from_user.id)
    await message.answer("👇 Indiki hereketi saýlaň:", reply_markup=main_menu_kb(admin_status))


# Админ-хендлеры
@dp.callback_query(F.data == "admin_back")
async def admin_back(callback: CallbackQuery):
    await callback.message.edit_text(
        "👑 Admin panel:",
        reply_markup=admin_menu_kb()
    )
    await callback.answer()


# Управление категориями
@dp.callback_query(F.data == "add_category")
async def add_category_start(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer(
        "📁 Täze kategoriýanyň adyny giriziň:",
        reply_markup=cancel_kb()
    )
    await state.set_state(AdminStates.add_category)
    await callback.answer()


@dp.message(AdminStates.add_category)
async def add_category_finish(message: Message, state: FSMContext):
    category_name = message.text
    try:
        cursor.execute("INSERT INTO categories (name) VALUES (?)", (category_name,))
        conn.commit()
        await message.answer(f"✅ Kategoriýa '{category_name}' goşuldy!")
    except sqlite3.IntegrityError:
        await message.answer("❌ Bu kategoriýa eýýäm bar")

    await state.clear()
    await message.answer("👑 Admin panel:", reply_markup=admin_menu_kb())


@dp.callback_query(F.data == "delete_category")
async def delete_category_start(callback: CallbackQuery):
    cursor.execute("SELECT id, name FROM categories")
    categories = cursor.fetchall()

    if not categories:
        await callback.answer("❌ Pozmak üçin kategoriýalar ýok")
        return

    builder = InlineKeyboardBuilder()
    for cat_id, name in categories:
        builder.add(types.InlineKeyboardButton(
            text=name,
            callback_data=f"del_cat_{cat_id}"
        ))
    builder.add(types.InlineKeyboardButton(
        text="🔙 Yza",
        callback_data="admin_back"
    ))
    builder.adjust(1)

    await callback.message.edit_text(
        "🗑 Pozmak üçin kategoriýa saýlaň:",
        reply_markup=builder.as_markup()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("del_cat_"))
async def delete_category_confirm(callback: CallbackQuery):
    cat_id = callback.data.split("_")[2]
    cursor.execute("SELECT name FROM categories WHERE id = ?", (cat_id,))
    result = cursor.fetchone()
    if result:
        cat_name = result[0]
    else:
        await callback.answer("Kategoriýa tapylmady")
        return

    builder = InlineKeyboardBuilder()
    builder.add(types.InlineKeyboardButton(
        text="✅ Hawa, poz",
        callback_data=f"delete_cat_confirm_{cat_id}"
    ))
    builder.add(types.InlineKeyboardButton(
        text="❌ Ýok, ýatyrmak",
        callback_data="admin_back"
    ))

    await callback.message.edit_text(
        f"❓ Kategoriýany pozmak isleýändiğiňize ynanýarsyňyzmy? '{cat_name}'?",
        reply_markup=builder.as_markup()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("delete_cat_confirm_"))
async def delete_category_final(callback: CallbackQuery):
    cat_id = callback.data.split("_")[3]

    # Удаляем все товары в категории
    cursor.execute("DELETE FROM items WHERE category_id = ?", (cat_id,))

    # Удаляем категорию
    cursor.execute("DELETE FROM categories WHERE id = ?", (cat_id,))
    conn.commit()

    await callback.message.edit_text(
        "✅ Kategoriýa we onuň harytlary üstünlikli pozuldy!",
        reply_markup=back_to_admin_kb()
    )
    await callback.answer()


# Управление товарами
@dp.callback_query(F.data == "add_item")
async def add_item_start(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer(
        "📝 Harydyň adyny giriziň:",
        reply_markup=cancel_kb()
    )
    await state.set_state(AdminStates.add_item_name)
    await callback.answer()


@dp.message(AdminStates.add_item_name)
async def add_item_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text)

    # Запрашиваем выбор категории
    cursor.execute("SELECT id, name FROM categories")
    categories = cursor.fetchall()

    if not categories:
        await message.answer("❌ Kategoriýalar ýok. Ilki kategoriýa goşuň.")
        await state.clear()
        return

    builder = InlineKeyboardBuilder()
    for cat_id, name in categories:
        builder.add(types.InlineKeyboardButton(
            text=name,
            callback_data=f"add_cat_{cat_id}"
        ))
    builder.adjust(1)

    await message.answer(
        "📁 Kategoriýa saýlaň:",
        reply_markup=builder.as_markup()
    )
    await state.set_state(AdminStates.add_item_category)


@dp.callback_query(AdminStates.add_item_category, F.data.startswith("add_cat_"))
async def add_item_category(callback: CallbackQuery, state: FSMContext):
    cat_id = callback.data.split("_")[2]
    await state.update_data(category_id=cat_id)
    await callback.message.answer("📝 Harydyň barada:")
    await state.set_state(AdminStates.add_item_description)
    await callback.answer()


@dp.message(AdminStates.add_item_description)
async def add_item_description(message: Message, state: FSMContext):
    await state.update_data(description=message.text)
    await message.answer("💵 Harydyň bahasyny giriziň:")
    await state.set_state(AdminStates.add_item_price)


@dp.message(AdminStates.add_item_price)
async def add_item_price(message: Message, state: FSMContext):
    try:
        price = float(message.text)
        if price <= 0:
            raise ValueError
    except:
        await message.answer("❌ Nädogry baha. 0-dan uly san giriziň")
        return

    await state.update_data(price=price)
    await message.answer("📦 Harydyň mukdaryny giriziň:")
    await state.set_state(AdminStates.add_item_quantity)


@dp.message(AdminStates.add_item_quantity)
async def add_item_quantity(message: Message, state: FSMContext):
    try:
        quantity = int(message.text)
        if quantity < 0:
            raise ValueError
    except:
        await message.answer("❌ Nädogry mukdar. 0-dan uly san giriziň")
        return

    await state.update_data(quantity=quantity)
    await message.answer("🖼 Harydyň suratyny iberiň (ýa-da 'ýok' ýazyň):")
    await state.set_state(AdminStates.add_item_photo)


@dp.message(AdminStates.add_item_photo, F.photo)
async def add_item_photo_yes(message: Message, state: FSMContext):
    photo_id = message.photo[-1].file_id
    data = await state.get_data()
    await save_item(data, photo_id)
    await message.answer("✅ Haryt goşuldy!", reply_markup=main_menu_kb(True))
    await state.clear()


@dp.message(AdminStates.add_item_photo)
async def add_item_photo_no(message: Message, state: FSMContext):
    if message.text.lower() == "ýok":
        data = await state.get_data()
        await save_item(data, None)
        await message.answer("✅ Haryt goşuldy!", reply_markup=main_menu_kb(True))
        await state.clear()
    else:
        await message.answer("🖼 Surat iberiň ýa-da 'ýok' ýazyň")


async def save_item(data, photo_id):
    cursor.execute(
        "INSERT INTO items (name, description, price, quantity, photo_id, category_id) VALUES (?, ?, ?, ?, ?, ?)",
        (data["name"], data["description"], data["price"], data["quantity"], photo_id, data["category_id"])
    )
    conn.commit()


# Редактирование товара
@dp.callback_query(F.data == "edit_item")
async def edit_item_start(callback: CallbackQuery):
    await callback.message.edit_text(
        "📦 Üýtgetmek üçin harydy saýlaň:",
        reply_markup=items_kb()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("item_"))
async def select_item_for_edit(callback: CallbackQuery, state: FSMContext):
    item_id = callback.data.split("_")[1]
    await state.update_data(item_id=item_id)
    await callback.message.edit_text(
        "📝 Üýtgetmek üçin meýdany saýlaň:",
        reply_markup=item_fields_kb()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("field_"))
async def select_field_for_edit(callback: CallbackQuery, state: FSMContext):
    field = callback.data.split("_")[1]
    await state.update_data(field=field)

    if field == "photo":
        await callback.message.answer("🖼 Täze surat iberiň:")
    elif field == "category":
        # Показываем список категорий для выбора
        cursor.execute("SELECT id, name FROM categories")
        categories = cursor.fetchall()

        if not categories:
            await callback.answer("❌ Kategoriýalar ýok. Ilki kategoriýa goşuň.")
            return

        builder = InlineKeyboardBuilder()
        for cat_id, name in categories:
            builder.add(types.InlineKeyboardButton(
                text=name,
                callback_data=f"edit_cat_{cat_id}"
            ))
        builder.adjust(1)

        await callback.message.answer(
            "📁 Täze kategoriýa saýlaň:",
            reply_markup=builder.as_markup()
        )
    else:
        field_name = {
            "name": "ady",
            "description": "barada",
            "price": "bahasy",
            "quantity": "mukdary"
        }.get(field, field)

        await callback.message.answer(f"✏️ Harydyň täze {field_name} giriziň:")

    await state.set_state(AdminStates.edit_item_value)
    await callback.answer()


@dp.callback_query(AdminStates.edit_item_value, F.data.startswith("edit_cat_"))
async def edit_item_category(callback: CallbackQuery, state: FSMContext):
    cat_id = callback.data.split("_")[2]
    data = await state.get_data()
    item_id = data["item_id"]

    cursor.execute(
        "UPDATE items SET category_id = ? WHERE id = ?",
        (cat_id, item_id)
    )
    conn.commit()

    await callback.message.answer("✅ Kategoriýa üstünlikli üýtgedildi!")
    await state.clear()
    await callback.message.answer("👑 Admin panel:", reply_markup=admin_menu_kb())
    await callback.answer()


@dp.message(AdminStates.edit_item_value)
async def edit_item_value(message: Message, state: FSMContext):
    data = await state.get_data()
    item_id = data["item_id"]
    field = data["field"]

    # Исправляем название поля для фото
    if field == "photo":
        db_field = "photo_id"
    else:
        db_field = field

    if field == "photo":
        if message.photo:
            new_value = message.photo[-1].file_id
        else:
            await message.answer("❌ Surat iberiň")
            return
    else:
        new_value = message.text
        if field == "price":
            try:
                new_value = float(new_value)
            except:
                await message.answer("❌ Nädogry baha. San giriziň")
                return
        elif field == "quantity":
            try:
                new_value = int(new_value)
            except:
                await message.answer("❌ Nädogry mukdar. San giriziň")
                return

    # Используем исправленное название поля в запросе
    cursor.execute(
        f"UPDATE items SET {db_field} = ? WHERE id = ?",
        (new_value, item_id)
    )
    conn.commit()

    await message.answer("✅ Haryt üstünlikli üýtgedildi!")

    # Возвращаемся в админ-панель
    admin_status = await is_admin(message.from_user.id)
    await message.answer("👑 Admin panel:", reply_markup=admin_menu_kb())
    await state.clear()


# Удаление товара
@dp.callback_query(F.data == "delete_item")
async def delete_item_start(callback: CallbackQuery):
    await callback.message.edit_text(
        "🗑 Pozmak üçin harydy saýlaň:",
        reply_markup=delete_items_kb()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("del_item_"))
async def delete_item_confirm(callback: CallbackQuery):
    item_id = callback.data.split("_")[2]
    cursor.execute("SELECT name FROM items WHERE id = ?", (item_id,))
    result = cursor.fetchone()
    if result:
        item_name = result[0]
    else:
        await callback.answer("Haryt tapylmady")
        return

    builder = InlineKeyboardBuilder()
    builder.add(types.InlineKeyboardButton(
        text="✅ Hawa, poz",
        callback_data=f"delete_confirm_{item_id}"
    ))
    builder.add(types.InlineKeyboardButton(
        text="❌ Ýok, ýatyrmak",
        callback_data="admin_back"
    ))

    await callback.message.edit_text(
        f"❓ Harydy pozmak isleýändiğiňize ynanýarsyňyzmy? '{item_name}'?",
        reply_markup=builder.as_markup()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("delete_confirm_"))
async def delete_item_final(callback: CallbackQuery):
    item_id = callback.data.split("_")[2]
    cursor.execute("DELETE FROM items WHERE id = ?", (item_id,))
    conn.commit()

    await callback.message.edit_text(
        "✅ Haryt üstünlikli pozuldy!",
        reply_markup=back_to_admin_kb()
    )
    await callback.answer()


# Управление админами
@dp.callback_query(F.data == "add_admin")
async def add_admin_start(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer(
        "👤 Admin etmek isleýän ulanyjy ID giriziň:",
        reply_markup=cancel_kb()
    )
    await state.set_state(AdminStates.add_admin)
    await callback.answer()


@dp.message(AdminStates.add_admin)
async def add_admin_finish(message: Message, state: FSMContext):
    try:
        user_id = int(message.text)
        cursor.execute("INSERT OR IGNORE INTO admins (user_id) VALUES (?)", (user_id,))
        conn.commit()
        await message.answer("✅ Ulanyjy admina goşuldy!")
    except:
        await message.answer("❌ Nädogry ID formaty. Ulanyjy ID giriziň")

    await state.clear()
    await message.answer("👑 Admin panel:", reply_markup=admin_menu_kb())


@dp.callback_query(F.data == "remove_admin")
async def remove_admin_start(callback: CallbackQuery):
    cursor.execute("SELECT user_id FROM admins")
    admins = cursor.fetchall()

    if not admins:
        await callback.answer("❌ Pozmak üçin adminlar ýok")
        return

    builder = InlineKeyboardBuilder()
    for admin in admins:
        admin_id = admin[0]
        builder.add(types.InlineKeyboardButton(
            text=f"👤 {admin_id}",
            callback_data=f"remove_admin_{admin_id}"
        ))
    builder.add(types.InlineKeyboardButton(
        text="🔙 Yza",
        callback_data="admin_back"
    ))
    builder.adjust(1)

    await callback.message.edit_text(
        "🗑 Pozmak üçin admin saýlaň:",
        reply_markup=builder.as_markup()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("remove_admin_"))
async def remove_admin_final(callback: CallbackQuery):
    admin_id = int(callback.data.split("_")[2])
    cursor.execute("DELETE FROM admins WHERE user_id = ?", (admin_id,))
    conn.commit()

    await callback.message.edit_text(
        f"✅ Ulanyjy {admin_id} adminlardan aýryldy!",
        reply_markup=back_to_admin_kb()
    )
    await callback.answer()


# Реквизиты оплаты
@dp.callback_query(F.data == "set_payment_details")
async def set_payment_details_start(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer(
        "💳 Töleg üçin täze rekwizidi giriziň:",
        reply_markup=cancel_kb()
    )
    await state.set_state(AdminStates.set_payment_details)
    await callback.answer()


@dp.message(AdminStates.set_payment_details)
async def set_payment_details_finish(message: Message, state: FSMContext):
    details = message.text
    cursor.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
        ('payment_details', details)
    )
    conn.commit()

    await message.answer("✅ Töleg maglumatlary üstünlikli üýtgedildi!")
    await state.clear()
    await message.answer("👑 Admin panel:", reply_markup=admin_menu_kb())


# Канал отзывов
@dp.callback_query(F.data == "set_reviews_channel")
async def set_reviews_channel_start(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer(
        "⭐️ Teswirler kanalynyn ssylkasyny giriziň:",
        reply_markup=cancel_kb()
    )
    await state.set_state(AdminStates.set_reviews_channel)
    await callback.answer()


@dp.message(AdminStates.set_reviews_channel)
async def set_reviews_channel_finish(message: Message, state: FSMContext):
    channel_link = message.text.strip()
    cursor.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
        ('reviews_channel', channel_link)
    )
    conn.commit()

    await message.answer("✅ Teswir kanaly üstünlikli üýtgedildi!")
    await state.clear()
    await message.answer("👑 Admin panel:", reply_markup=admin_menu_kb())


# Пополнение баланса
@dp.callback_query(F.data == "deposit_balance")
async def deposit_balance_start(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer(
        "👤 Ulanyjy ID giriziň:",
        reply_markup=cancel_kb()
    )
    await state.set_state(AdminStates.deposit_user)
    await callback.answer()


@dp.message(AdminStates.deposit_user)
async def deposit_balance_user(message: Message, state: FSMContext):
    try:
        user_id = int(message.text)
        await state.update_data(user_id=user_id)
        await message.answer("💵 Doldyrmak üçin mukdary giriziň:")
        await state.set_state(AdminStates.deposit_amount)
    except:
        await message.answer("❌ Nädogry ID formaty. Ulanyjy ID giriziň")


@dp.message(AdminStates.deposit_amount)
async def deposit_balance_amount(message: Message, state: FSMContext):
    try:
        amount = float(message.text)
        if amount <= 0:
            raise ValueError

        data = await state.get_data()
        user_id = data["user_id"]

        # Проверяем существование пользователя
        cursor.execute("SELECT 1 FROM users WHERE user_id = ?", (user_id,))
        user_exists = cursor.fetchone()

        if not user_exists:
            # Создаем пользователя если не существует
            cursor.execute(
                "INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)",
                (user_id, f"user_{user_id}")
            )

        # Обновляем баланс
        cursor.execute(
            "UPDATE users SET balance = balance + ? WHERE user_id = ?",
            (amount, user_id)
        )
        conn.commit()

        # Уведомляем пользователя
        try:
            await bot.send_message(
                user_id,
                f"✅ Admin {amount} TMT balansyňyza goşdy."
            )
        except:
            pass

        await message.answer(f"✅ Ulanyjy {user_id} balansy {amount} TMT ýüklendi.")
    except:
        await message.answer("❌ Nädogry mukdar. 0-dan uly san giriziň")

    await state.clear()
    await message.answer("👑 Admin panel:", reply_markup=admin_menu_kb())


# Списание баланса
@dp.callback_query(F.data == "withdraw_balance")
async def withdraw_balance_start(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer(
        "👤 Ulanyjy ID giriziň:",
        reply_markup=cancel_kb()
    )
    await state.set_state(AdminStates.withdraw_user)
    await callback.answer()


@dp.message(AdminStates.withdraw_user)
async def withdraw_balance_user(message: Message, state: FSMContext):
    try:
        user_id = int(message.text)
        await state.update_data(user_id=user_id)
        await message.answer("💵 Aýyrmak üçin mukdary giriziň:")
        await state.set_state(AdminStates.withdraw_amount)
    except:
        await message.answer("❌ Nädogry ID formaty. Ulanyjy ID giriziň")


@dp.message(AdminStates.withdraw_amount)
async def withdraw_balance_amount(message: Message, state: FSMContext):
    try:
        amount = float(message.text)
        if amount <= 0:
            raise ValueError

        data = await state.get_data()
        user_id = data["user_id"]

        # Проверяем баланс
        cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
        balance = cursor.fetchone()[0]

        if balance < amount:
            await message.answer("❌ Ulanyjynyň balansynda ýeterlik pul ýok")
            return

        # Обновляем баланс
        cursor.execute(
            "UPDATE users SET balance = balance - ? WHERE user_id = ?",
            (amount, user_id)
        )
    except:
        await message.answer("❌ Nädogry mukdar. 0-dan uly san giriziň")

    await state.clear()
    await message.answer("👑 Admin panel:", reply_markup=admin_menu_kb())


# Рассылка
@dp.callback_query(F.data == "send_message")
async def send_message_start(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer(
        "📢 Ibermek üçin habarynyzy giriziň:",
        reply_markup=cancel_kb()
    )
    await state.set_state(AdminStates.send_message)
    await callback.answer()


@dp.message(AdminStates.send_message)
async def send_message_finish(message: Message, state: FSMContext):
    text = message.text
    cursor.execute("SELECT user_id FROM users")
    users = cursor.fetchall()

    count = 0
    for user in users:
        try:
            await bot.send_message(user[0], text)
            count += 1
        except:
            continue

    await message.answer(f"✅ Habar {count} ulanyja iberildi!")
    await state.clear()
    await message.answer("👑 Admin panel:", reply_markup=admin_menu_kb())


# Просмотр подтверждений
@dp.callback_query(F.data == "view_confirmation")
async def confirmations_menu(callback: CallbackQuery):
    await callback.message.edit_text(
        "Tassyklamalar:",
        reply_markup=confirmation_menu_kb()
    )
    await callback.answer()


@dp.callback_query(F.data == "view_payment_confirmation")
async def show_payment_confirmations(callback: CallbackQuery):
    cursor.execute("SELECT id, user_id, amount FROM payments WHERE status='pending'")
    payments = cursor.fetchall()

    if not payments:
        await callback.answer("✅ Tassyklamalar ýok")
        return

    builder = InlineKeyboardBuilder()
    for payment in payments:
        pay_id, user_id, amount = payment
        builder.add(types.InlineKeyboardButton(
            text=f"Töleg #{pay_id} - {amount} TMT - Ulanyjy: {user_id}",
            callback_data=f"view_payment_{pay_id}"
        ))
    builder.add(types.InlineKeyboardButton(
        text="🔙 Yza",
        callback_data="view_confirmation"
    ))
    builder.adjust(1)

    await callback.message.edit_text(
        "Garaşylýan tölegler:",
        reply_markup=builder.as_markup()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("view_payment_"))
async def view_payment_details(callback: CallbackQuery):
    pay_id = callback.data.split("_")[2]
    cursor.execute("SELECT * FROM payments WHERE id=?", (pay_id,))
    payment = cursor.fetchone()

    if not payment:
        await callback.answer("Töleg tapylmady")
        return

    pay_id, user_id, amount, status, message_ids = payment

    text = (f"🆔 Töleg # {pay_id}\n"
            f"👤 Ulanyjy: {user_id}\n"
            f"💵 Mukdar: {amount} TMT\n"
            f"📝 Status: {status}")

    builder = InlineKeyboardBuilder()
    builder.add(types.InlineKeyboardButton(
        text="✅ Tassykla",
        callback_data=f"confirm_payment_{pay_id}"
    ))
    builder.add(types.InlineKeyboardButton(
        text="❌ Ýatyrmak",
        callback_data=f"reject_payment_{pay_id}"
    ))
    builder.add(types.InlineKeyboardButton(
        text="🔙 Yza",
        callback_data="view_payment_confirmation"
    ))

    await callback.message.edit_text(
        text,
        reply_markup=builder.as_markup()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("confirm_payment_"))
async def confirm_payment(callback: CallbackQuery):
    pay_id = callback.data.split("_")[2]
    cursor.execute("SELECT user_id, amount, message_ids FROM payments WHERE id=?", (pay_id,))
    payment = cursor.fetchone()

    if payment:
        user_id, amount, message_ids = payment
        cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, user_id))
        cursor.execute("UPDATE payments SET status='confirmed' WHERE id=?", (pay_id,))
        conn.commit()

        try:
            await bot.send_message(user_id, f"✅ {amount} TMT balansyňyza goşuldy!")
        except:
            pass

        # Удаляем сообщения у админов
        await delete_admin_messages(message_ids)

        await callback.message.edit_text(
            f"✅ Töleg #{pay_id} tassyklandy!",
            reply_markup=back_to_admin_kb()
        )
    else:
        await callback.answer("Töleg tapylmady")

    await callback.answer()


@dp.callback_query(F.data.startswith("reject_payment_"))
async def reject_payment(callback: CallbackQuery):
    pay_id = callback.data.split("_")[2]
    cursor.execute("SELECT message_ids FROM payments WHERE id=?", (pay_id,))
    payment = cursor.fetchone()

    if payment:
        message_ids = payment[0]
        # Удаляем сообщения у админов
        await delete_admin_messages(message_ids)

    cursor.execute("UPDATE payments SET status='rejected' WHERE id=?", (pay_id,))
    conn.commit()

    cursor.execute("SELECT user_id, amount FROM payments WHERE id=?", (pay_id,))
    payment = cursor.fetchone()

    if payment:
        user_id, amount = payment
        try:
            await bot.send_message(user_id, f"❌ {amount} TMT tölegiňiz ýatyryldy!")
        except:
            pass

    await callback.message.edit_text(
        f"❌ Töleg #{pay_id} ýatyryldy!",
        reply_markup=back_to_admin_kb()
    )
    await callback.answer()


@dp.callback_query(F.data == "view_purchase_confirmation")
async def show_purchase_confirmations(callback: CallbackQuery):
    cursor.execute("SELECT id, user_id, item_id FROM purchases WHERE status='pending'")
    purchases = cursor.fetchall()

    if not purchases:
        await callback.answer("✅ Tassyklamalar ýok")
        return

    builder = InlineKeyboardBuilder()
    for purchase in purchases:
        pur_id, user_id, item_id = purchase
        cursor.execute("SELECT name FROM items WHERE id=?", (item_id,))
        item_result = cursor.fetchone()
        item_name = item_result[0] if item_result else "Näbelli haryt"

        builder.add(types.InlineKeyboardButton(
            text=f"Satyn alyş #{pur_id} - {item_name} - Ulanyjy: {user_id}",
            callback_data=f"view_purchase_{pur_id}"
        ))
    builder.add(types.InlineKeyboardButton(
        text="🔙 Yza",
        callback_data="view_confirmation"
    ))
    builder.adjust(1)

    await callback.message.edit_text(
        "Garaşylýan satyn alyşlar:",
        reply_markup=builder.as_markup()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("view_purchase_"))
async def view_purchase_details(callback: CallbackQuery):
    pur_id = callback.data.split("_")[2]
    cursor.execute("SELECT * FROM purchases WHERE id=?", (pur_id,))
    purchase = cursor.fetchone()

    if not purchase:
        await callback.answer("Satyn alyş tapylmady")
        return

    pur_id, user_id, item_id, username, status, message_ids = purchase
    cursor.execute("SELECT name FROM items WHERE id=?", (item_id,))
    item_result = cursor.fetchone()
    item_name = item_result[0] if item_result else "Näbelli haryt"

    text = (f"🆔 Satyn alyş # {pur_id}\n"
            f"👤 Ulanyjy: {user_id}\n"
            f"📦 Haryt: {item_name}\n"
            f"👤 Ulanyjy ady: @{username}\n"
            f"📝 Status: {status}")

    builder = InlineKeyboardBuilder()
    builder.add(types.InlineKeyboardButton(
        text="✅ Tassykla",
        callback_data=f"confirm_purchase_{pur_id}"
    ))
    builder.add(types.InlineKeyboardButton(
        text="❌ Ýatyrmak",
        callback_data=f"reject_purchase_{pur_id}"
    ))
    builder.add(types.InlineKeyboardButton(
        text="🔙 Yza",
        callback_data="view_purchase_confirmation"
    ))

    await callback.message.edit_text(
        text,
        reply_markup=builder.as_markup()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("confirm_purchase_"))
async def confirm_purchase(callback: CallbackQuery):
    pur_id = callback.data.split("_")[2]
    cursor.execute("SELECT user_id, item_id, message_ids FROM purchases WHERE id=?", (pur_id,))
    purchase = cursor.fetchone()

    if purchase:
        user_id, item_id, message_ids = purchase
        cursor.execute("SELECT price FROM items WHERE id=?", (item_id,))
        price = cursor.fetchone()[0]

        # Проверяем баланс
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (user_id,))
        balance = cursor.fetchone()[0]

        if balance < price:
            # Возвращаем товар
            cursor.execute("UPDATE items SET quantity = quantity + 1 WHERE id=?", (item_id,))
            cursor.execute("UPDATE purchases SET status='rejected' WHERE id=?", (pur_id,))
            conn.commit()

            # Уведомляем пользователя
            try:
                await bot.send_message(user_id, "❌ Satyn alyşyňyz ýatyryldy. Sebäbi: balansyňyzda ýeterlik pul ýok.")
            except:
                pass

            await callback.answer("❌ Ulanyjynyň balansy ýeterlik däl", show_alert=True)
            return

        # Списание денег
        cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (price, user_id))
        cursor.execute("UPDATE purchases SET status='confirmed' WHERE id=?", (pur_id,))
        conn.commit()

        try:
            await bot.send_message(user_id, "✅ Satyn alyşyňyz tassyklandy! Haryt iberildi.")
        except:
            pass

        # Удаляем сообщения у админов
        await delete_admin_messages(message_ids)

        await callback.message.edit_text(
            f"✅ Satyn alyş #{pur_id} tassyklandy!",
            reply_markup=back_to_admin_kb()
        )
    else:
        await callback.answer("Satyn alyş tapylmady")

    await callback.answer()


@dp.callback_query(F.data.startswith("reject_purchase_"))
async def reject_purchase(callback: CallbackQuery):
    pur_id = callback.data.split("_")[2]
    cursor.execute("SELECT user_id, item_id, message_ids FROM purchases WHERE id=?", (pur_id,))
    purchase = cursor.fetchone()

    if purchase:
        user_id, item_id, message_ids = purchase
        # Возвращаем товар
        if item_id:
            cursor.execute("UPDATE items SET quantity = quantity + 1 WHERE id=?", (item_id,))
        cursor.execute("UPDATE purchases SET status='rejected' WHERE id=?", (pur_id,))
        conn.commit()

        try:
            await bot.send_message(user_id, "❌ Satyn alyşyňyz ýatyryldy.")
        except:
            pass

        # Удаляем сообщения у админов
        await delete_admin_messages(message_ids)

        await callback.message.edit_text(
            f"❌ Satyn alyş #{pur_id} ýatyryldy!",
            reply_markup=back_to_admin_kb()
        )
    await callback.answer()


# Обработчики подтверждения админа
@dp.callback_query(F.data.startswith("confirm_"))
async def admin_confirm(callback: CallbackQuery):
    data = callback.data.split("_")
    if len(data) < 3:
        await callback.answer("Nädogry sorag")
        return

    operation_type = data[1]
    operation_id = data[2]

    if operation_type == 'purchase':
        await process_purchase_confirm(callback, operation_id)
    elif operation_type == 'payment':
        await process_payment_confirm(callback, operation_id)


@dp.callback_query(F.data.startswith("reject_"))
async def admin_reject(callback: CallbackQuery):
    data = callback.data.split("_")
    if len(data) < 3:
        await callback.answer("Nädogry sorag")
        return

    operation_type = data[1]
    operation_id = data[2]

    if operation_type == 'purchase':
        await process_purchase_reject(callback, operation_id)
    elif operation_type == 'payment':
        await process_payment_reject(callback, operation_id)


async def process_payment_confirm(callback: CallbackQuery, pay_id: str):
    # Проверяем статус платежа
    cursor.execute("SELECT status, message_ids FROM payments WHERE id=?", (pay_id,))
    payment = cursor.fetchone()

    if not payment:
        await callback.answer("Töleg tapylmady")
        return

    status, message_ids = payment

    if status != 'pending':
        await callback.answer("Bu töleg eýýäm işlenen", show_alert=True)
        # Удаляем кнопки
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except:
            pass
        return

    cursor.execute("SELECT user_id, amount FROM payments WHERE id=?", (pay_id,))
    payment_data = cursor.fetchone()

    if not payment_data:
        await callback.answer("Töleg tapylmady")
        return

    user_id, amount = payment_data

    # Обновляем статус платежа
    cursor.execute("UPDATE payments SET status = 'confirmed' WHERE id = ?", (pay_id,))

    # Обновляем баланс
    cursor.execute(
        "UPDATE users SET balance = balance + ? WHERE user_id = ?",
        (amount, user_id)
    )
    conn.commit()

    # Уведомляем пользователя
    try:
        await bot.send_message(
            user_id,
            f"✅ {amount} TMT tölegiňiz tassyklandy!"
        )
    except:
        pass

    # Удаляем сообщения у всех админов
    await delete_admin_messages(message_ids)

    # Редактируем текущее сообщение
    try:
        if callback.message.caption:
            await callback.message.edit_caption(
                caption=callback.message.caption + "\n\n✅ Tassyklandy",
                reply_markup=None
            )
        elif callback.message.text:
            await callback.message.edit_text(
                text=callback.message.text + "\n\n✅ Tassyklandy",
                reply_markup=None
            )
    except:
        pass

    await callback.answer("Töleg tassyklandy")


async def process_purchase_confirm(callback: CallbackQuery, pur_id: str):
    # Проверяем статус покупки
    cursor.execute("SELECT status, message_ids FROM purchases WHERE id=?", (pur_id,))
    purchase = cursor.fetchone()

    if not purchase:
        await callback.answer("Satyn alyş tapylmady")
        return

    status, message_ids = purchase

    if status != 'pending':
        await callback.answer("Bu sargyt eýýäm işlenen", show_alert=True)
        # Удаляем кнопки
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except:
            pass
        return

    cursor.execute("SELECT user_id, item_id FROM purchases WHERE id=?", (pur_id,))
    purchase_data = cursor.fetchone()

    if not purchase_data:
        await callback.answer("Satyn alyş tapylmady")
        return

    user_id, item_id = purchase_data

    # Получаем цену товара
    cursor.execute("SELECT price FROM items WHERE id=?", (item_id,))
    price = cursor.fetchone()[0]

    # Проверяем баланс пользователя
    cursor.execute("SELECT balance FROM users WHERE user_id=?", (user_id,))
    balance = cursor.fetchone()[0]

    if balance < price:
        # Возвращаем товар
        cursor.execute("UPDATE items SET quantity = quantity + 1 WHERE id=?", (item_id,))
        cursor.execute("UPDATE purchases SET status='rejected' WHERE id=?", (pur_id,))
        conn.commit()

        # Уведомляем пользователя
        try:
            await bot.send_message(
                user_id,
                "❌ Satyn alyşyňyz ýatyryldy. Sebäbi: balansyňyzda ýeterlik pul ýok."
            )
        except:
            pass

        await callback.answer("❌ Ulanyjynyň balansy ýeterlik däl", show_alert=True)
        return

    # Списание денег
    cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (price, user_id))
    cursor.execute("UPDATE purchases SET status='confirmed' WHERE id=?", (pur_id,))
    conn.commit()

    # Уведомляем пользователя
    try:
        await bot.send_message(
            user_id,
            "✅ Satyn alyşyňyz tassyklandy! Haryt iberildi."
        )
    except:
        pass

    # Удаляем сообщения у всех админов
    await delete_admin_messages(message_ids)

    # Редактируем текущее сообщение
    try:
        if callback.message.caption:
            await callback.message.edit_caption(
                caption=callback.message.caption + "\n\n✅ Tassyklandy",
                reply_markup=None
            )
        elif callback.message.text:
            await callback.message.edit_text(
                text=callback.message.text + "\n\n✅ Tassyklandy",
                reply_markup=None
            )
    except:
        pass

    await callback.answer("Satyn alyş tassyklandy")


async def process_payment_reject(callback: CallbackQuery, pay_id: str):
    # Проверяем статус платежа
    cursor.execute("SELECT status, message_ids FROM payments WHERE id=?", (pay_id,))
    payment = cursor.fetchone()

    if not payment:
        await callback.answer("Töleg tapylmady")
        return

    status, message_ids = payment

    if status != 'pending':
        await callback.answer("Bu töleg eýýäm işlenen", show_alert=True)
        # Удаляем кнопки
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except:
            pass
        return

    # Обновляем статус платежа
    cursor.execute("UPDATE payments SET status = 'rejected' WHERE id = ?", (pay_id,))
    conn.commit()

    # Удаляем сообщения у всех админов
    await delete_admin_messages(message_ids)

    # Редактируем текущее сообщение
    try:
        if callback.message.caption:
            await callback.message.edit_caption(
                caption=callback.message.caption + "\n\n❌ Ýatyryldy",
                reply_markup=None
            )
        elif callback.message.text:
            await callback.message.edit_text(
                text=callback.message.text + "\n\n❌ Ýatyryldy",
                reply_markup=None
            )
    except:
        pass

    await callback.answer("Töleg ýatyryldy")


async def process_purchase_reject(callback: CallbackQuery, pur_id: str):
    # Проверяем статус покупки
    cursor.execute("SELECT status, message_ids FROM purchases WHERE id=?", (pur_id,))
    purchase = cursor.fetchone()

    if not purchase:
        await callback.answer("Satyn alyş tapylmady")
        return

    status, message_ids = purchase

    if status != 'pending':
        await callback.answer("Bu sargyt eýýäm işlenen", show_alert=True)
        # Удаляем кнопки
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except:
            pass
        return

    cursor.execute("SELECT item_id FROM purchases WHERE id=?", (pur_id,))
    item_id = cursor.fetchone()
    if item_id:
        item_id = item_id[0]
        # Возвращаем товар
        cursor.execute(
            "UPDATE items SET quantity = quantity + 1 WHERE id = ?",
            (item_id,)
        )

    # Обновляем статус покупки
    cursor.execute("UPDATE purchases SET status = 'rejected' WHERE id = ?", (pur_id,))
    conn.commit()

    # Удаляем сообщения у всех админов
    await delete_admin_messages(message_ids)

    # Редактируем текущее сообщение
    try:
        if callback.message.caption:
            await callback.message.edit_caption(
                caption=callback.message.caption + "\n\n❌ Ýatyryldy",
                reply_markup=None
            )
        elif callback.message.text:
            await callback.message.edit_text(
                text=callback.message.text + "\n\n❌ Ýatyryldy",
                reply_markup=None
            )
    except:
        pass

    await callback.answer("Satyn alyş ýatyryldy")


# Обработчик ответа на поддержку
@dp.callback_query(F.data.startswith("answer_"))
async def answer_support(callback: CallbackQuery, state: FSMContext):
    data = callback.data.split("_")
    if len(data) < 3:
        await callback.answer("Nädogry sorag")
        return

    user_id = data[1]
    support_id = data[2]

    # Удаляем сообщения у всех админов
    cursor.execute("SELECT admin_message_ids FROM support_messages WHERE id=?", (support_id,))
    message_ids = cursor.fetchone()
    if message_ids and message_ids[0]:
        await delete_admin_messages(message_ids[0])

    # Удаляем запись
    cursor.execute("DELETE FROM support_messages WHERE id=?", (support_id,))
    conn.commit()

    await state.update_data(support_user_id=user_id)
    await callback.message.answer(
        f"✍️ Ulanyja @{user_id} jogabynyzy giriziň:",
        reply_markup=cancel_kb()
    )
    await state.set_state(AdminStates.support_reply)
    await callback.answer()


@dp.message(AdminStates.support_reply)
async def send_support_answer(message: Message, state: FSMContext):
    data = await state.get_data()
    user_id = data["support_user_id"]

    try:
        await bot.send_message(
            user_id,
            f"✉️ Goldawdan jogap:\n\n{message.text}"
        )
        await message.answer("✅ Jogap iberildi", reply_markup=main_menu_kb(True))
    except Exception as e:
        await message.answer(f"❌ Jogap iberilmedi: {e}", reply_markup=main_menu_kb(True))

    await state.clear()


# Запуск бота
async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())