import asyncio
import logging
import sqlite3
import uuid
import time
import base64
import random
import os
from contextlib import contextmanager
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from pathlib import Path

from config import Config

# ========== ТВОИ ДАННЫЕ ==========
TOKEN = "8664657949:AAHaiSFUBraL6TruFw3tkDbQ8DtLRd37J_4"
ADMIN_ID = 8199502546
# =================================

# ========== ТОКЕН БОТА-ЧЕКЕРА ==========
CHECKER_BOT_TOKEN = "8635992961:AAF4vvWPaT3HRDZ9B0bBtKTMR391eT13Dow"
# =======================================

# ========== BASE64 КАРТИНКА ДЛЯ ПРОФИЛЯ ==========
AVATAR_BASE64 = "iVBORw0KGgoAAAANSUhEUgAAAGQAAABkCAYAAABw4pVUAAAACXBIWXMAAAsTAAALEwEAmpwYAAAAAXNSR0IArs4c6QAAAARnQU1BAACxjwv8YQUAAAJjSURBVHgB7ZxBbtNAFIbfeHYaxT9I3YQNS1YlVqxZsURiU24QJS5B4gJlj8QBihCbLrqoqgSqxC3KLlKTpkmd+DMvcRRPxpnYkzGjzDdS7GjG45n3/c8zkwEAAAAAAADAf3x0nBPn+HyS+kMpJufkVFzibpJ2XkkspN90nCfnvJM4Rd4BAAAAAAAAAM4JbxVHJyR2XhR53n2H9BnfFqWH8E2RexMRH0XqYtB3vCVSDhFJFRHh1ngqEnISYFdEjl7mYhIhZqJYvUJc0Z+IiBBnkSov4hwiH6U8Nssb9jKKiHDEkZ1HmEYM+5ATIa3iGN2I+YDYGfdhPyIixJhW0uCNiBhrSsU2YjwgNsZ9EDHmRMhTmlXyNxHjPuxHRIgxreSLiAnRj4gIMQZ2nxP5JTFmRLj3eUC+EZEoYlwYEXJN3iISJ/2QxCDGjAiX90R+SeQjImLcF7oRg+AzIsS4X/RL4kOIeSHGpSYiQozLhYj4cCPmhUjzIUbMCRFjXmhBxLgQYlwIIWJciDEhJvUQY0qMeiHGpBh1QowJMUok3Lwnj6bMIn3FqPOMECPMSB2cA2LUCjFqhBhlQowSIUaJECNGiDGtRKlQyxGjRqhRIcSIEWKUCDHKhBghRokQo0SIUSLEuO/6G2wBfCVEiHEhSlyIUrHnVKJdiNEu5JgQo12I8SDEHkKMByH2EGI8CDkQYkqE2EOI8SDEHkKMByHGhah/HgIAAAAAAACAf+ILl5cIuM/y8vIAAAAASUVORK5CYII="
# =================================================

# Создаём ботов
bot = Bot(token=TOKEN)
checker_bot = Bot(token=CHECKER_BOT_TOKEN)
dp = Dispatcher()
logging.basicConfig(level=logging.INFO)


class WithdrawStates(StatesGroup):
    waiting_for_nick = State()
    waiting_for_amount = State()


# ========== РАБОТА С БАЗОЙ ДАННЫХ ==========

@contextmanager
def get_db():
    conn = None
    try:
        conn = sqlite3.connect('funtime_bot.db', timeout=10)
        conn.row_factory = sqlite3.Row
        yield conn
    finally:
        if conn:
            conn.close()


def retry_on_lock(max_retries=3, delay=1):
    def decorator(func):
        def wrapper(*args, **kwargs):
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except sqlite3.OperationalError as e:
                    if "database is locked" in str(e) and attempt < max_retries - 1:
                        print(f"⚠️ БД заблокирована, попытка {attempt + 1}/{max_retries}...")
                        time.sleep(delay * (attempt + 1))
                        continue
                    raise
            return None
        return wrapper
    return decorator


def init_db():
    with get_db() as conn:
        c = conn.cursor()

        c.execute('''CREATE TABLE IF NOT EXISTS users
                     (user_id INTEGER PRIMARY KEY,
                      username TEXT,
                      first_name TEXT,
                      minecraft_nick TEXT,
                      balance INTEGER DEFAULT 0,
                      total_earned INTEGER DEFAULT 0,
                      referrer_id INTEGER,
                      referral_count INTEGER DEFAULT 0,
                      referral_earnings INTEGER DEFAULT 0,
                      last_daily TIMESTAMP,
                      created_at TIMESTAMP)''')

        c.execute('''CREATE TABLE IF NOT EXISTS user_farms
                     (id INTEGER PRIMARY KEY AUTOINCREMENT,
                      user_id INTEGER,
                      farm_type TEXT,
                      level INTEGER DEFAULT 1,
                      last_collected TIMESTAMP,
                      purchased_at TIMESTAMP)''')

        c.execute('''CREATE TABLE IF NOT EXISTS referrals
                     (id INTEGER PRIMARY KEY AUTOINCREMENT,
                      referrer_id INTEGER,
                      referral_id INTEGER,
                      bonus_given INTEGER DEFAULT 0,
                      created_at TIMESTAMP)''')

        c.execute('''CREATE TABLE IF NOT EXISTS withdrawals
                     (id INTEGER PRIMARY KEY AUTOINCREMENT,
                      withdrawal_id TEXT UNIQUE,
                      user_id INTEGER,
                      minecraft_nick TEXT,
                      amount INTEGER,
                      kk_amount INTEGER,
                      status TEXT DEFAULT 'pending',
                      created_at TIMESTAMP,
                      completed_at TIMESTAMP)''')

        c.execute('''CREATE TABLE IF NOT EXISTS user_tasks
                     (id INTEGER PRIMARY KEY AUTOINCREMENT,
                      user_id INTEGER,
                      task_index INTEGER,
                      completed INTEGER DEFAULT 0,
                      completed_at TIMESTAMP)''')

        conn.commit()
        print("✅ База данных создана!")
        print(f"📁 Текущая папка: {os.getcwd()}")


@retry_on_lock()
def get_user(user_id):
    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        return c.fetchone()


@retry_on_lock()
def create_user(user_id, username, first_name, referrer_id=None):
    with get_db() as conn:
        c = conn.cursor()

        c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        if c.fetchone():
            return

        c.execute('''INSERT INTO users 
                     (user_id, username, first_name, balance, total_earned, 
                      referrer_id, referral_count, referral_earnings, last_daily, created_at)
                     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                  (user_id, username, first_name, 0, 0, referrer_id, 0, 0, None, datetime.now()))

        if referrer_id and referrer_id != user_id:
            c.execute("SELECT * FROM users WHERE user_id = ?", (referrer_id,))
            if c.fetchone():
                c.execute("UPDATE users SET balance = balance + ?, referral_earnings = referral_earnings + ?, referral_count = referral_count + 1 WHERE user_id = ?",
                          (Config.REFERRAL_BONUS, Config.REFERRAL_BONUS, referrer_id))
                c.execute('''INSERT INTO referrals (referrer_id, referral_id, bonus_given, created_at)
                             VALUES (?, ?, ?, ?)''',
                          (referrer_id, user_id, Config.REFERRAL_BONUS, datetime.now()))

        conn.commit()


@retry_on_lock()
def get_user_balance(user_id):
    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
        result = c.fetchone()
        return result['balance'] if result else 0


@retry_on_lock()
def update_balance(user_id, amount):
    with get_db() as conn:
        c = conn.cursor()
        c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
        if amount > 0:
            c.execute("UPDATE users SET total_earned = total_earned + ? WHERE user_id = ?", (amount, user_id))
        conn.commit()


@retry_on_lock()
def save_minecraft_nick(user_id, nick):
    with get_db() as conn:
        c = conn.cursor()
        c.execute("UPDATE users SET minecraft_nick = ? WHERE user_id = ?", (nick, user_id))
        conn.commit()


@retry_on_lock()
def get_last_daily(user_id):
    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT last_daily FROM users WHERE user_id = ?", (user_id,))
        result = c.fetchone()
        return result['last_daily'] if result else None


@retry_on_lock()
def set_last_daily(user_id):
    with get_db() as conn:
        c = conn.cursor()
        c.execute("UPDATE users SET last_daily = ? WHERE user_id = ?", (datetime.now(), user_id))
        conn.commit()


def can_claim_daily(user_id):
    last = get_last_daily(user_id)
    if not last:
        return True
    last_date = datetime.fromisoformat(last).date()
    today = datetime.now().date()
    return last_date < today


# ========== ЗАДАНИЯ ==========

@retry_on_lock()
def get_user_tasks(user_id):
    with get_db() as conn:
        c = conn.cursor()

        tasks_status = []
        for i, task in enumerate(Config.TASKS):
            c.execute("SELECT completed FROM user_tasks WHERE user_id = ? AND task_index = ?", (user_id, i))
            result = c.fetchone()
            completed = result['completed'] if result else 0
            tasks_status.append({
                "index": i,
                "name": task["name"],
                "url": task["url"],
                "username": task.get("username", ""),
                "reward": task["reward"],
                "completed": completed
            })

        return tasks_status


@retry_on_lock()
def mark_task_completed(user_id, task_index):
    with get_db() as conn:
        c = conn.cursor()

        c.execute("SELECT completed FROM user_tasks WHERE user_id = ? AND task_index = ?", (user_id, task_index))
        result = c.fetchone()

        if result and result['completed'] == 1:
            return False, "❌ Задание уже выполнено!"

        if result:
            c.execute("UPDATE user_tasks SET completed = 1, completed_at = ? WHERE user_id = ? AND task_index = ?",
                      (datetime.now(), user_id, task_index))
        else:
            c.execute("INSERT INTO user_tasks (user_id, task_index, completed, completed_at) VALUES (?, ?, ?, ?)",
                      (user_id, task_index, 1, datetime.now()))

        reward = Config.TASKS[task_index]["reward"]
        c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (reward, user_id))
        c.execute("UPDATE users SET total_earned = total_earned + ? WHERE user_id = ?", (reward, user_id))

        conn.commit()

        return True, f"✅ Ты получил {Config.format_number(reward)} монет за подписку на {Config.TASKS[task_index]['name']}!"


async def check_user_subscription(user_id, channel_username):
    try:
        chat_member = await checker_bot.get_chat_member(
            chat_id=f"@{channel_username}",
            user_id=user_id
        )
        subscribed_statuses = ["member", "administrator", "creator"]
        return chat_member.status in subscribed_statuses
    except Exception as e:
        print(f"Ошибка проверки подписки: {e}")
        return False


# ========== ФЕРМЫ ==========

@retry_on_lock()
def get_user_farms(user_id):
    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT * FROM user_farms WHERE user_id = ?", (user_id,))
        return c.fetchall()


@retry_on_lock()
def buy_farm(user_id, farm_type):
    if farm_type not in Config.FARMS:
        return False, "❌ Такой фермы не существует!"

    farm = Config.FARMS[farm_type]
    price = farm["price"]

    with get_db() as conn:
        c = conn.cursor()

        c.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
        user = c.fetchone()
        if not user or user['balance'] < price:
            return False, f"❌ Недостаточно монет! Нужно {Config.format_number(price)} монет"

        c.execute("SELECT * FROM user_farms WHERE user_id = ? AND farm_type = ?", (user_id, farm_type))
        if c.fetchone():
            return False, f"❌ Ферма {farm['name']} уже куплена!"

        c.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (price, user_id))
        c.execute('''INSERT INTO user_farms (user_id, farm_type, level, last_collected, purchased_at)
                     VALUES (?, ?, ?, ?, ?)''',
                  (user_id, farm_type, 1, datetime.now(), datetime.now()))

        conn.commit()
        return True, f"✅ Ты купил {farm['name']} за {Config.format_number(price)} монет!"


@retry_on_lock()
def collect_farm(user_id, farm):
    farm_type = farm['farm_type']
    if farm_type not in Config.FARMS:
        return False, "❌ Ферма не найдена!"

    farm_data = Config.FARMS[farm_type]
    last_collected = datetime.fromisoformat(farm['last_collected'])
    now = datetime.now()

    hours_passed = (now - last_collected).total_seconds() / 3600

    if hours_passed < farm_data["hours"]:
        remaining = farm_data["hours"] * 60 - ((now - last_collected).total_seconds() / 60)
        hours_left = int(remaining // 60)
        mins_left = int(remaining % 60)
        return False, f"⏳ Следующий сбор через {hours_left}ч {mins_left}мин"

    max_periods = 28
    periods = int(hours_passed // farm_data["hours"])
    periods = min(periods, max_periods)

    if periods == 0:
        periods = 1

    total_income = farm_data["income"] * periods

    with get_db() as conn:
        c = conn.cursor()

        c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (total_income, user_id))
        c.execute("UPDATE users SET total_earned = total_earned + ? WHERE user_id = ?", (total_income, user_id))

        new_time = last_collected + timedelta(hours=farm_data["hours"] * periods)
        c.execute("UPDATE user_farms SET last_collected = ? WHERE id = ?", (new_time, farm['id']))

        conn.commit()

    return True, f"💰 Ты собрал {Config.format_number(total_income)} монет с {farm_data['name']}!"


# ========== КОМАНДЫ ==========

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    args = message.text.split()
    referrer_id = None

    if len(args) > 1:
        try:
            referrer_id = int(args[1])
            if referrer_id == message.from_user.id:
                referrer_id = None
        except:
            pass

    create_user(
        user_id=message.from_user.id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
        referrer_id=referrer_id
    )

    await show_main_menu(message)


async def show_main_menu(message: types.Message):
    user_id = message.from_user.id
    balance = get_user_balance(user_id)

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💰 Профиль", callback_data="profile")],
        [InlineKeyboardButton(text="🏭 Мои фермы", callback_data="my_farms")],
        [InlineKeyboardButton(text="🛒 Магазин ферм", callback_data="shop_farms")],
        [InlineKeyboardButton(text="👥 Рефералы", callback_data="referrals")],
        [InlineKeyboardButton(text="📋 Задания", callback_data="tasks")],
        [InlineKeyboardButton(text="💎 Вывод", callback_data="withdraw")]
    ])

    text = (
        "<b>🎮 Главное меню FunMine</b>\n\n"
        "<blockquote>Приветствую! Тут ты можешь зарабатывать монеты и выводить их прямо на сервер FunTime.</blockquote>\n\n"
        "<b>Твои возможности:</b>\n"
        "• <i>Получай монеты через рефералы</i> ⚡️\n"
        "• <i>Получай ежедневные бонусы</i> 🎁\n"
        "• <i>Выполняй задания и получай награду</i> 📋\n"
        "• <i>Выводи валюту на свой ник в игре</i> 📝\n\n"
        f"💰 <b>Твой баланс:</b> <i>{Config.format_number(balance)}</i> монет\n\n"
        "<i>Воспользуйся кнопками ниже</i>"
    )

    await message.answer(text, parse_mode="HTML", reply_markup=keyboard)


@dp.callback_query(F.data == "profile")
@dp.callback_query(F.data == "profile")
async def show_profile(callback: types.CallbackQuery):
    """Показывает профиль пользователя с картинкой"""
    user_id = callback.from_user.id
    user = get_user(user_id)
    farms = get_user_farms(user_id)

    if not user:
        await callback.answer("❌ Ошибка: пользователь не найден")
        return

    bot_info = await bot.get_me()
    referral_link = f"https://t.me/{bot_info.username}?start={user_id}"

    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT COUNT(*) as count FROM referrals WHERE referrer_id = ?", (user_id,))
        referral_count = c.fetchone()['count']

    caption = (
        f"<b>👤 Профиль игрока</b>\n\n"
        f"<blockquote>Привет, {callback.from_user.first_name}! Твоя статистика в FunMine</blockquote>\n\n"
        f"<b>📊 Основная информация:</b>\n"
        f"• 🆔 <b>ID:</b> <code>{user_id}</code>\n"
        f"• 🎮 <b>Minecraft ник:</b> {user['minecraft_nick'] or '<i>не указан</i>'}\n"
        f"• 💰 <b>Баланс:</b> <i>{Config.format_number(user['balance'])}</i> монет\n"
        f"• 📈 <b>Всего заработано:</b> <i>{Config.format_number(user['total_earned'])}</i> монет\n"
        f"• 🏭 <b>Ферм:</b> <i>{len(farms)}</i>\n\n"
        f"<b>👥 Реферальная система:</b>\n"
        f"• 👥 <b>Приглашено друзей:</b> <i>{referral_count}</i>\n"
        f"• 💎 <b>Заработано с рефералов:</b> <i>{Config.format_number(user['referral_earnings'])}</i> монет\n\n"
        f"<b>🔗 Твоя реферальная ссылка:</b>\n"
        f"<code>{referral_link}</code>\n\n"
        f"<i>📌 Отправь ссылку друзьям — получай {Config.format_number(Config.REFERRAL_BONUS)} монет за каждого!</i>"
    )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎁 Ежедневный бонус", callback_data="daily")],
        [InlineKeyboardButton(text="📋 Скопировать ссылку", callback_data=f"copy_ref_{user_id}")],
        [InlineKeyboardButton(text="◀️ Назад в меню", callback_data="back_to_main")]
    ])

    # Пытаемся отправить картинку
    try:
        # Путь к картинке
        avatar_path = os.path.join(os.getcwd(), "avatar.png")
        
        print(f"🔍 Ищу картинку по пути: {avatar_path}")
        
        if os.path.exists(avatar_path):
            print("✅ Картинка найдена!")
            photo = FSInputFile(avatar_path)
            await callback.message.answer_photo(
                photo=photo,
                caption=caption,
                parse_mode="HTML",
                reply_markup=keyboard
            )
            # Удаляем старое сообщение
            try:
                await callback.message.delete()
            except:
                pass
        else:
            print("❌ Картинка не найдена!")
            await callback.message.edit_text(caption, parse_mode="HTML", reply_markup=keyboard)
            
    except Exception as e:
        print(f"Ошибка: {e}")
        await callback.message.edit_text(caption, parse_mode="HTML", reply_markup=keyboard)

    await callback.answer()

@dp.callback_query(F.data == "daily")
async def claim_daily(callback: types.CallbackQuery):
    user_id = callback.from_user.id

    if can_claim_daily(user_id):
        bonus = Config.get_daily_bonus()
        update_balance(user_id, bonus)
        set_last_daily(user_id)

        text = (
            f"🎁 **Ежедневный бонус получен!**\n\n"
            f"💰 Ты получил **{Config.format_number(bonus)}** монет!\n"
            f"✨ Возвращайся завтра за новым бонусом!\n\n"
            f"📊 Диапазон бонуса:\n"
            f"└ Минимум: {Config.format_number(Config.DAILY_BONUS_MIN)} монет\n"
            f"└ Максимум: {Config.format_number(Config.DAILY_BONUS_MAX)} монет"
        )

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="👤 Вернуться в профиль", callback_data="profile")],
            [InlineKeyboardButton(text="🏠 В главное меню", callback_data="back_to_main")]
        ])

        try:
            await callback.message.delete()
        except:
            pass

        await callback.message.answer(
            text=text,
            parse_mode="Markdown",
            reply_markup=keyboard
        )
    else:
        await callback.answer("🎁 Ты уже получал бонус сегодня! Возвращайся завтра.", show_alert=True)

    await callback.answer()


@dp.callback_query(F.data == "my_farms")
async def show_my_farms(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    farms = get_user_farms(user_id)

    if not farms:
        min_price = Config.format_number(Config.FARMS['berry']['price'])
        max_price = Config.format_number(Config.FARMS['melon']['price'])

        text = (
            "🏭 **У тебя пока нет ферм**\n\n"
            "Купи свою первую ферму в магазине и начни зарабатывать пассивный доход!\n\n"
            f"💰 Минимальная ферма: {min_price} монет\n"
            f"💎 Максимальная ферма: {max_price} монет"
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🛒 Перейти в магазин", callback_data="shop_farms")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")]
        ])
    else:
        text = "🏭 **Мои фермы**\n\n"
        keyboard_rows = []
        total_income_6h = 0

        for farm in farms:
            farm_type = farm['farm_type']
            if farm_type not in Config.FARMS:
                continue

            farm_data = Config.FARMS[farm_type]
            last_collected = datetime.fromisoformat(farm['last_collected'])
            next_collect = last_collected + timedelta(hours=farm_data["hours"])
            now = datetime.now()
            income = farm_data["income"]
            total_income_6h += income

            if now >= next_collect:
                status = "✅ ГОТОВО К СБОРУ!"
            else:
                minutes_left = int((next_collect - now).total_seconds() / 60)
                hours_left = minutes_left // 60
                mins_left = minutes_left % 60
                if hours_left > 0:
                    status = f"⏳ {hours_left}ч {mins_left}мин"
                else:
                    status = f"⏳ {mins_left}мин"

            text += (
                f"└ **{farm_data['name']}**\n"
                f"   ├ 📊 Доход: {Config.format_number(income)} монет / {farm_data['hours']}ч\n"
                f"   └ {status}\n\n"
            )
            keyboard_rows.append([
                InlineKeyboardButton(
                    text=f"📦 Собрать {farm_data['name']}",
                    callback_data=f"collect_{farm['id']}"
                )
            ])

        text += f"✨ **Общий доход за 6 часов:** {Config.format_number(total_income_6h)} монет"

        keyboard_rows.append([InlineKeyboardButton(text="🛒 Купить ещё", callback_data="shop_farms")])
        keyboard_rows.append([InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")])
        keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_rows)

    try:
        await callback.message.delete()
    except:
        pass

    await callback.message.answer(
        text=text,
        parse_mode="Markdown",
        reply_markup=keyboard
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("collect_"))
async def process_collect(callback: types.CallbackQuery):
    farm_id = int(callback.data.replace("collect_", ""))
    user_id = callback.from_user.id

    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT * FROM user_farms WHERE id = ? AND user_id = ?", (farm_id, user_id))
        farm = c.fetchone()

    if not farm:
        await callback.answer("❌ Ферма не найдена")
        return

    success, message = collect_farm(user_id, farm)
    await callback.answer(message, show_alert=True)

    if success:
        await show_my_farms(callback)


@dp.callback_query(F.data == "shop_farms")
async def show_shop(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    balance = get_user_balance(user_id)
    existing_farms = [f['farm_type'] for f in get_user_farms(user_id)]

    text = f"🛒 **Магазин ферм**\n\n💰 Твой баланс: **{Config.format_number(balance)}** монет\n\n"
    keyboard_rows = []

    for farm_type in Config.FARM_ORDER:
        farm = Config.FARMS[farm_type]
        price = farm["price"]
        income = farm["income"]
        name = farm["name"]
        hours = farm["hours"]

        if farm_type in existing_farms:
            text += f"~~{name}~~ ✅ (уже куплена)\n\n"
        else:
            text += (
                f"└ **{name}**\n"
                f"   ├ 💰 Цена: {Config.format_number(price)} монет\n"
                f"   └ ⚡ Доход: {Config.format_number(income)} монет / {hours}ч\n\n"
            )
            keyboard_rows.append([
                InlineKeyboardButton(
                    text=f"💰 Купить {name} за {Config.format_number(price)} монет",
                    callback_data=f"buy_{farm_type}"
                )
            ])

    keyboard_rows.append([InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")])
    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_rows)

    try:
        await callback.message.delete()
    except:
        pass

    await callback.message.answer(
        text=text,
        parse_mode="Markdown",
        reply_markup=keyboard
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("buy_"))
async def process_buy(callback: types.CallbackQuery):
    farm_type = callback.data.replace("buy_", "")
    user_id = callback.from_user.id

    success, message = buy_farm(user_id, farm_type)

    await callback.answer(message, show_alert=True)

    if success:
        await show_shop(callback)


@dp.callback_query(F.data == "referrals")
async def show_referrals(callback: types.CallbackQuery):
    user_id = callback.from_user.id

    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT COUNT(*) as count FROM referrals WHERE referrer_id = ?", (user_id,))
        count = c.fetchone()['count']

        c.execute("SELECT referral_earnings FROM users WHERE user_id = ?", (user_id,))
        earnings = c.fetchone()['referral_earnings']

    bot_info = await bot.get_me()
    referral_link = f"https://t.me/{bot_info.username}?start={user_id}"

    text = (
        f"👥 **Реферальная программа**\n\n"
        f"💰 За каждого приглашенного друга ты получаешь **{Config.format_number(Config.REFERRAL_BONUS)}** монет!\n"
        f"✨ Друзья получают стартовый бонус за регистрацию!\n\n"
        f"📊 **Твоя статистика:**\n"
        f"└ 👥 Приглашено: {count} друзей\n"
        f"└ 💰 Заработано: {Config.format_number(earnings)} монет\n\n"
        f"🔗 **Твоя реферальная ссылка:**\n"
        f"`{referral_link}`\n\n"
        f"📋 Нажми на ссылку, чтобы скопировать и поделиться с друзьями!"
    )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")]
    ])

    try:
        await callback.message.delete()
    except:
        pass

    await callback.message.answer(
        text=text,
        parse_mode="Markdown",
        reply_markup=keyboard
    )
    await callback.answer()


# ========== ЗАДАНИЯ ==========

@dp.callback_query(F.data == "tasks")
async def show_tasks(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    tasks = get_user_tasks(user_id)

    completed_count = sum(1 for t in tasks if t["completed"])
    total_reward = sum(t["reward"] for t in tasks if not t["completed"])
    total_reward_str = Config.format_number(total_reward)

    text = "📋 **Задания на подписку**\n\n"
    text += f"📊 Выполнено: {completed_count}/{len(tasks)}\n"
    if total_reward > 0:
        text += f"💰 Доступно наград: {total_reward_str} монет\n\n"
    else:
        text += "🎉 Ты выполнил все задания!\n\n"

    text += "Подпишись на каналы ниже и получи монеты:\n\n"

    keyboard_rows = []

    for task in tasks:
        reward_str = Config.format_number(task["reward"])
        if task["completed"]:
            text += f"✅ **{task['name']}**\n"
            text += f"└ ✅ Выполнено +{reward_str} монет\n\n"
        else:
            text += f"❌ **{task['name']}**\n"
            text += f"└ 🎁 Награда: {reward_str} монет\n\n"
            keyboard_rows.append([
                InlineKeyboardButton(
                    text=f"📢 {task['name']}", 
                    url=task["url"]
                ),
                InlineKeyboardButton(
                    text="✅ Проверить", 
                    callback_data=f"check_task_{task['index']}"
                )
            ])

    keyboard_rows.append([InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")])
    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_rows)

    try:
        await callback.message.delete()
    except:
        pass

    await callback.message.answer(
        text=text,
        parse_mode="Markdown",
        reply_markup=keyboard
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("check_task_"))
async def check_task(callback: types.CallbackQuery):
    task_index = int(callback.data.replace("check_task_", ""))
    user_id = callback.from_user.id

    tasks = get_user_tasks(user_id)
    if tasks[task_index]["completed"]:
        await callback.answer("❌ Задание уже выполнено!", show_alert=True)
        return

    task = Config.TASKS[task_index]
    channel_username = task.get("username", "")

    if not channel_username:
        channel_username = task["url"].replace("https://t.me/", "").replace("/", "")

    await callback.answer("🔍 Проверяю подписку...", show_alert=False)

    is_subscribed = await check_user_subscription(user_id, channel_username)

    if is_subscribed:
        success, message = mark_task_completed(user_id, task_index)
        await callback.answer(message, show_alert=True)

        if success:
            await show_tasks(callback)
    else:
        reward_str = Config.format_number(task["reward"])
        text = (
            f"❌ **Ты не подписан на канал!**\n\n"
            f"📌 Канал: **{task['name']}**\n"
            f"💰 Награда: **{reward_str}** монет\n\n"
            f"📢 Нажми на кнопку ниже, подпишись на канал,\n"
            f"а затем снова нажми **'Проверить'**.\n\n"
            f"⚠️ **Важно:** Бот-чекер должен быть администратором канала!"
        )

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"📢 {task['name']}", url=task["url"])],
            [InlineKeyboardButton(text="🔄 Проверить снова", callback_data=f"check_task_{task_index}")],
            [InlineKeyboardButton(text="◀️ Назад к заданиям", callback_data="tasks")]
        ])

        try:
            await callback.message.delete()
        except:
            pass

        await callback.message.answer(
            text=text,
            parse_mode="Markdown",
            reply_markup=keyboard
        )

    await callback.answer()


# ========== ВЫВОД СРЕДСТВ ==========

@dp.callback_query(F.data == "withdraw")
async def withdraw_start(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    user = get_user(user_id)
    balance = user['balance'] if user else 0

    if balance < Config.MIN_WITHDRAW:
        progress = Config.get_withdraw_progress(balance)
        await callback.answer(
            f"❌ Минимальная сумма вывода: {Config.format_number(Config.MIN_WITHDRAW)} монет\n\n"
            f"📈 Твой прогресс:\n{progress}",
            show_alert=True
        )
        return

    if user and user['minecraft_nick']:
        text = (
            f"💎 **Вывод средств**\n\n"
            f"💰 Твой баланс: **{Config.format_number(balance)}** монет\n"
            f"📉 Минимальный вывод: {Config.format_number(Config.MIN_WITHDRAW)} монет\n"
            f"💱 Курс: 200 монет = 1 КК\n\n"
            f"🎮 Твой Minecraft ник: **{user['minecraft_nick']}**\n\n"
            f"📝 Введи сумму в монетах (минимум {Config.format_number(Config.MIN_WITHDRAW)}):"
        )
        await state.set_state(WithdrawStates.waiting_for_amount)
    else:
        text = (
            "⛔ **Укажи свой Minecraft ник**\n\n"
            "Для вывода средств на сервер FunTime необходимо указать свой игровой ник.\n\n"
            "📝 Введи свой ник в чат:"
        )
        await state.set_state(WithdrawStates.waiting_for_nick)

    try:
        await callback.message.delete()
    except:
        pass

    await callback.message.answer(
        text=text,
        parse_mode="Markdown"
    )
    await callback.answer()


@dp.message(WithdrawStates.waiting_for_nick)
async def process_nick(message: types.Message, state: FSMContext):
    nick = message.text.strip()

    if len(nick) < 3 or len(nick) > 16:
        await message.answer("❌ Ник должен быть от 3 до 16 символов. Попробуй еще раз:")
        return

    save_minecraft_nick(message.from_user.id, nick)

    balance = get_user_balance(message.from_user.id)

    await message.answer(
        f"✅ Ник **{nick}** сохранен!\n\n"
        f"💰 Твой баланс: {Config.format_number(balance)} монет\n"
        f"📉 Минимальный вывод: {Config.format_number(Config.MIN_WITHDRAW)} монет\n"
        f"💱 Курс: 200 монет = 1 КК\n\n"
        f"📝 Введи сумму в монетах (минимум {Config.format_number(Config.MIN_WITHDRAW)}):",
        parse_mode="Markdown"
    )
    await state.set_state(WithdrawStates.waiting_for_amount)


@dp.message(WithdrawStates.waiting_for_amount)
async def process_amount(message: types.Message, state: FSMContext):
    try:
        amount = int(message.text.strip())
    except ValueError:
        await message.answer("❌ Введи целое число:")
        return

    if amount < Config.MIN_WITHDRAW:
        await message.answer(f"❌ Минимальная сумма вывода — {Config.format_number(Config.MIN_WITHDRAW)} монет. Попробуй еще раз:")
        return

    balance = get_user_balance(message.from_user.id)

    if amount > balance:
        await message.answer(f"❌ У тебя только {Config.format_number(balance)} монет. Введи меньшую сумму:")
        return

    user = get_user(message.from_user.id)
    minecraft_nick = user['minecraft_nick']
    kk_amount = amount // 200

    withdrawal_id = str(uuid.uuid4())[:8].upper()

    with get_db() as conn:
        c = conn.cursor()
        c.execute('''INSERT INTO withdrawals 
                     (withdrawal_id, user_id, minecraft_nick, amount, kk_amount, created_at)
                     VALUES (?, ?, ?, ?, ?, ?)''',
                  (withdrawal_id, message.from_user.id, minecraft_nick, amount, kk_amount, datetime.now()))
        conn.commit()

    admin_text = (
        f"💰 **НОВАЯ ЗАЯВКА НА ВЫВОД**\n\n"
        f"└ 🆔 ID: #{withdrawal_id}\n"
        f"└ 👤 Игрок: @{message.from_user.username}\n"
        f"└ 🎮 Minecraft: {minecraft_nick}\n"
        f"└ 💰 Монет: {Config.format_number(amount)}\n"
        f"└ 👑 КК: {kk_amount} KK\n"
        f"└ ⏱ Время: {datetime.now().strftime('%d.%m.%Y %H:%M')}\n\n"
        f"❗ Зайди на сервер и выдай {kk_amount} КК игроку {minecraft_nick}"
    )

    admin_keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Я выдал", callback_data=f"done_{withdrawal_id}")],
        [InlineKeyboardButton(text="👤 Профиль игрока", url=f"tg://user?id={message.from_user.id}")]
    ])

    await bot.send_message(ADMIN_ID, admin_text, parse_mode="Markdown", reply_markup=admin_keyboard)

    await message.answer(
        f"✅ **Заявка #{withdrawal_id} создана!**\n\n"
        f"📊 **Детали заявки:**\n"
        f"└ 💰 Сумма: {Config.format_number(amount)} монет\n"
        f"└ 👑 Получишь на сервере: {kk_amount} КК\n"
        f"└ 🎮 Ник: {minecraft_nick}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📌 **ИНСТРУКЦИЯ ПОЛУЧЕНИЯ:**\n\n"
        f"1️⃣ Зайди на сервер **FunTime**\n"
        f"2️⃣ Выставь на **АУКЦИОН** любой товар\n"
        f"3️⃣ Укажи цену: **{kk_amount} КК**\n"
        f"4️⃣ Длительность: любая\n"
        f"5️⃣ Администратор выкупит товар и переведет тебе монеты\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"⏳ Заявка обрабатывается. Ожидай выкупа на аукционе!",
        parse_mode="Markdown"
    )

    await state.clear()


@dp.callback_query(F.data.startswith("done_"))
async def mark_as_done(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("❌ Только администратор может отмечать заявки!", show_alert=True)
        return

    withdrawal_id = callback.data.replace("done_", "")

    with get_db() as conn:
        c = conn.cursor()

        c.execute("SELECT user_id, amount, kk_amount FROM withdrawals WHERE withdrawal_id = ?", (withdrawal_id,))
        withdrawal = c.fetchone()

        if withdrawal:
            c.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?",
                      (withdrawal['amount'], withdrawal['user_id']))
            c.execute('''UPDATE withdrawals 
                         SET status = 'completed', completed_at = ? 
                         WHERE withdrawal_id = ?''',
                      (datetime.now(), withdrawal_id))
            conn.commit()

            try:
                await bot.send_message(
                    withdrawal['user_id'],
                    f"✅ **Заявка #{withdrawal_id} выполнена!**\n\n"
                    f"💰 {Config.format_number(withdrawal['amount'])} монет ({withdrawal['kk_amount']} КК) успешно переведены!\n"
                    f"✨ Проверь аукцион — администратор выкупил твой товар!\n\n"
                    f"Спасибо, что пользуешься FunMine!",
                    parse_mode="Markdown"
                )
            except:
                pass

    await callback.message.edit_text(
        callback.message.text + f"\n\n✅ **ВЫПОЛНЕНО**\n└ Админ: @{callback.from_user.username}\n└ Время: {datetime.now().strftime('%d.%m.%Y %H:%M')}",
        parse_mode="Markdown"
    )
    await callback.answer("✅ Заявка отмечена как выполненная!")


@dp.callback_query(F.data == "back_to_main")
async def back_to_main(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    balance = get_user_balance(user_id)

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💰 Профиль", callback_data="profile")],
        [InlineKeyboardButton(text="🏭 Мои фермы", callback_data="my_farms")],
        [InlineKeyboardButton(text="🛒 Магазин ферм", callback_data="shop_farms")],
        [InlineKeyboardButton(text="👥 Рефералы", callback_data="referrals")],
        [InlineKeyboardButton(text="📋 Задания", callback_data="tasks")],
        [InlineKeyboardButton(text="💎 Вывод", callback_data="withdraw")]
    ])

    text = (
        "<b>🎮 Главное меню FunMine</b>\n\n"
        "<blockquote>Приветствую! Тут ты можешь зарабатывать монеты и выводить их прямо на сервер FunTime.</blockquote>\n\n"
        "<b>Твои возможности:</b>\n"
        "• <i>Получай монеты через рефералы</i> ⚡️\n"
        "• <i>Получай ежедневные бонусы</i> 🎁\n"
        "• <i>Выполняй задания и получай награду</i> 📋\n"
        "• <i>Выводи валюту на свой ник в игре</i> 📝\n\n"
        f"💰 <b>Твой баланс:</b> <i>{Config.format_number(balance)}</i> монет\n\n"
        "<i>Воспользуйся кнопками ниже</i>"
    )

    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=keyboard)
    await callback.answer()


@dp.callback_query(F.data.startswith("copy_ref_"))
async def copy_referral_link(callback: types.CallbackQuery):
    user_id = callback.data.replace("copy_ref_", "")
    bot_info = await bot.get_me()
    referral_link = f"https://t.me/{bot_info.username}?start={user_id}"

    await callback.answer(
        text="🔗 Ссылка готова! Нажми на сообщение ниже, чтобы скопировать",
        show_alert=False
    )

    await callback.message.answer(
        f"🔗 <b>Твоя реферальная ссылка:</b>\n"
        f"<code>{referral_link}</code>\n\n"
        f"📤 <i>Отправь её друзьям — за каждого получишь {Config.format_number(Config.REFERRAL_BONUS)} монет!</i>",
        parse_mode="HTML"
    )


# ========== АДМИНСКИЕ КОМАНДЫ ==========

@dp.message(Command("add"))
async def add_money(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer("❌ У вас нет прав для использования этой команды!")
        return

    args = message.text.split()

    if len(args) < 3:
        await message.answer(
            "❌ Неправильный формат!\n\n"
            "Использование:\n"
            "`/add @username 1000` - выдать монеты по юзернейму\n"
            "`/add 123456789 1000` - выдать монеты по ID\n\n"
            "Пример: `/add @FunMineTime 50000000`",
            parse_mode="Markdown"
        )
        return

    target = args[1]
    try:
        amount = int(args[2])
    except ValueError:
        await message.answer("❌ Сумма должна быть числом!")
        return

    if target.startswith("@"):
        username = target.replace("@", "")
        with get_db() as conn:
            c = conn.cursor()
            c.execute("SELECT user_id FROM users WHERE username = ?", (username,))
            result = c.fetchone()
            if not result:
                await message.answer(f"❌ Пользователь с username @{username} не найден в базе!")
                return
            user_id = result['user_id']
    else:
        try:
            user_id = int(target)
        except ValueError:
            await message.answer("❌ ID должен быть числом!")
            return

        user = get_user(user_id)
        if not user:
            await message.answer(f"❌ Пользователь с ID {user_id} не найден в базе!")
            return

    update_balance(user_id, amount)

    await message.answer(
        f"✅ Успешно!\n\n"
        f"👤 Пользователь: {user_id}\n"
        f"💰 Выдано: {Config.format_number(amount)} монет"
    )

    try:
        await bot.send_message(
            user_id,
            f"🎉 **Вам начислены монеты!**\n\n"
            f"💰 Получено: **{Config.format_number(amount)}** монет\n"
            f"✨ Хорошей игры на FunMine!",
            parse_mode="Markdown"
        )
    except:
        pass


@dp.message(Command("balance"))
async def check_balance(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer("❌ У вас нет прав для использования этой команды!")
        return

    args = message.text.split()

    if len(args) < 2:
        balance = get_user_balance(ADMIN_ID)
        await message.answer(
            f"👑 **Ваш баланс:** {Config.format_number(balance)} монет",
            parse_mode="Markdown"
        )
        return

    target = args[1]

    if target.startswith("@"):
        username = target.replace("@", "")
        with get_db() as conn:
            c = conn.cursor()
            c.execute("SELECT user_id FROM users WHERE username = ?", (username,))
            result = c.fetchone()
            if not result:
                await message.answer(f"❌ Пользователь с username @{username} не найден!")
                return
            user_id = result['user_id']
    else:
        try:
            user_id = int(target)
        except ValueError:
            await message.answer("❌ ID должен быть числом!")
            return

    user = get_user(user_id)
    if not user:
        await message.answer(f"❌ Пользователь с ID {user_id} не найден!")
        return

    await message.answer(
        f"👤 **Пользователь:** {user['first_name'] or user_id}\n"
        f"💰 **Баланс:** {Config.format_number(user['balance'])} монет",
        parse_mode="Markdown"
    )


@dp.message(Command("reset"))
async def reset_user(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer("❌ У вас нет прав для использования этой команды!")
        return

    args = message.text.split()

    if len(args) < 2:
        await message.answer(
            "❌ Укажите пользователя!\n\n"
            "Использование:\n"
            "`/reset @username` - сбросить баланс\n"
            "`/reset 123456789` - сбросить баланс по ID",
            parse_mode="Markdown"
        )
        return

    target = args[1]

    if target.startswith("@"):
        username = target.replace("@", "")
        with get_db() as conn:
            c = conn.cursor()
            c.execute("SELECT user_id FROM users WHERE username = ?", (username,))
            result = c.fetchone()
            if not result:
                await message.answer(f"❌ Пользователь с username @{username} не найден!")
                return
            user_id = result['user_id']
    else:
        try:
            user_id = int(target)
        except ValueError:
            await message.answer("❌ ID должен быть числом!")
            return

    user = get_user(user_id)
    if not user:
        await message.answer(f"❌ Пользователь с ID {user_id} не найден!")
        return

    old_balance = user['balance']

    with get_db() as conn:
        c = conn.cursor()
        c.execute("UPDATE users SET balance = 0 WHERE user_id = ?", (user_id,))
        conn.commit()

    await message.answer(
        f"✅ Баланс сброшен!\n\n"
        f"👤 Пользователь: {user['first_name'] or user_id}\n"
        f"📉 Было: {Config.format_number(old_balance)} монет\n"
        f"📈 Стало: 0 монет"
    )

    try:
        await bot.send_message(
            user_id,
            f"⚠️ **Ваш баланс был сброшен администратором!**\n\n"
            f"📉 Было: {Config.format_number(old_balance)} монет\n"
            f"📈 Стало: 0 монет\n\n"
            f"По всем вопросам обращайтесь к администрации.",
            parse_mode="Markdown"
        )
    except:
        pass


# ========== ЗАПУСК БОТА ==========

async def main():
    print("🚀 Запускаем бота FunMine...")
    print("📊 Экономика бота:")
    print(f"   • Ферм: {len(Config.FARMS)} штук")
    print(f"   • Мин. вывод: {Config.format_number(Config.MIN_WITHDRAW)} монет")
    print(f"   • Ежедневный бонус: {Config.format_number(Config.DAILY_BONUS_MIN)}-{Config.format_number(Config.DAILY_BONUS_MAX)} монет")
    print(f"   • Реферальный бонус: {Config.format_number(Config.REFERRAL_BONUS)} монет")
    print(f"   • Заданий: {len(Config.TASKS)} штук")
    print("   • Вывод через аукцион: инструкция отправляется пользователю")
    init_db()
    print("✅ Бот FunMine запущен! Нажми Ctrl+C для остановки")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())