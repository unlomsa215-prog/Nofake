import telebot
from telebot import types
import sqlite3
import re
import threading
import os
import time
import requests
from datetime import datetime

# --- НАСТРОЙКИ ---
TOKEN = '8819743454:AAE61RNRf4lMiwjc2r1IVpeTLCIuh6EWHPo'
ADMIN_ID = 8644165935
BOT_USERNAME = "RCK_MAX_BOT"  # username бота (без @)

bot = telebot.TeleBot(TOKEN)
db_lock = threading.Lock()

# --- ИНИЦИАЛИЗАЦИЯ БАЗЫ ДАННЫХ ---
def init_db():
    with db_lock:
        conn = sqlite3.connect('database.db', check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute('''CREATE TABLE IF NOT EXISTS users
                          (user_id INTEGER PRIMARY KEY,
                           balance INTEGER DEFAULT 0,
                           accs_count INTEGER DEFAULT 0,
                           state TEXT DEFAULT 'main',
                           current_phone_id INTEGER DEFAULT 0,
                           referrer_id INTEGER DEFAULT NULL,
                           referral_earnings REAL DEFAULT 0)''')
        cursor.execute('''CREATE TABLE IF NOT EXISTS queue
                          (id INTEGER PRIMARY KEY AUTOINCREMENT,
                           user_id INTEGER,
                           phone TEXT,
                           status TEXT DEFAULT 'waiting')''')
        cursor.execute('''CREATE TABLE IF NOT EXISTS config
                          (key TEXT PRIMARY KEY, value TEXT)''')
        cursor.execute("INSERT OR IGNORE INTO config (key, value) VALUES ('status', 'работает')")
        cursor.execute("INSERT OR IGNORE INTO config (key, value) VALUES ('price', '6')")
        cursor.execute('''CREATE TABLE IF NOT EXISTS withdrawals
                          (id INTEGER PRIMARY KEY AUTOINCREMENT,
                           user_id INTEGER,
                           amount INTEGER,
                           username TEXT,
                           status TEXT DEFAULT 'pending',
                           created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
        cursor.execute('''CREATE TABLE IF NOT EXISTS transactions
                          (id INTEGER PRIMARY KEY AUTOINCREMENT,
                           user_id INTEGER,
                           type TEXT,
                           amount INTEGER,
                           description TEXT,
                           created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
        try:
            cursor.execute("ALTER TABLE users ADD COLUMN referrer_id INTEGER DEFAULT NULL")
        except sqlite3.OperationalError:
            pass
        try:
            cursor.execute("ALTER TABLE users ADD COLUMN referral_earnings REAL DEFAULT 0")
        except sqlite3.OperationalError:
            pass
        conn.commit()
        conn.close()

init_db()

# --- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ---
def execute_db(query, args=(), fetchone=False, fetchall=False, commit=False):
    with db_lock:
        conn = sqlite3.connect('database.db', check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(query, args)
        res = None
        if fetchone:
            res = cursor.fetchone()
        if fetchall:
            res = cursor.fetchall()
        if commit:
            conn.commit()
        conn.close()
        return res

def add_transaction(user_id, trans_type, amount, description):
    execute_db("INSERT INTO transactions (user_id, type, amount, description) VALUES (?, ?, ?, ?)",
               (user_id, trans_type, amount, description), commit=True)

def get_user(user_id, referrer_id=None):
    user = execute_db("SELECT balance, accs_count, state, current_phone_id, referrer_id, referral_earnings FROM users WHERE user_id = ?", (user_id,), fetchone=True)
    if not user:
        if referrer_id:
            execute_db("INSERT INTO users (user_id, referrer_id) VALUES (?, ?)", (user_id, referrer_id), commit=True)
        else:
            execute_db("INSERT INTO users (user_id) VALUES (?)", (user_id,), commit=True)
        return {'balance': 0, 'accs_count': 0, 'state': 'main', 'current_phone_id': 0, 'referrer_id': None, 'referral_earnings': 0}
    return dict(user)

def update_state(user_id, state, phone_id=0):
    execute_db("UPDATE users SET state = ?, current_phone_id = ? WHERE user_id = ?", (state, phone_id, user_id), commit=True)

def format_phone(phone_str):
    digits = re.sub(r'\D', '', phone_str)
    if len(digits) == 11 and digits.startswith(('7', '8')):
        return '+7' + digits[1:]
    elif len(digits) == 10 and digits.startswith('9'):
        return '+7' + digits
    return None

def get_username(user_id):
    try:
        chat = bot.get_chat(user_id)
        return chat.username or f"user{user_id}"
    except:
        return f"user{user_id}"

def get_current_price():
    return int(execute_db("SELECT value FROM config WHERE key = 'price'", fetchone=True)['value'])

def set_current_price(price):
    execute_db("UPDATE config SET value = ? WHERE key = 'price'", (str(price),), commit=True)

def send_main_menu(user_id):
    bot_status = execute_db("SELECT value FROM config WHERE key = 'status'", fetchone=True)[0]
    status_emoji = "🟢" if bot_status == "работает" else "🔴"
    
    # Кнопки в 2 ряда по 2 штуки
    markup = types.InlineKeyboardMarkup(row_width=2)
    btn1 = types.InlineKeyboardButton("🔴 Сдать MAX", callback_data="submit_max")
    btn2 = types.InlineKeyboardButton("🔴 Баланс", callback_data="balance")
    btn3 = types.InlineKeyboardButton("🔴 Вывести средства", callback_data="withdraw")
    btn4 = types.InlineKeyboardButton("🔴 История операций", callback_data="history")
    btn5 = types.InlineKeyboardButton("🔴 О нас", callback_data="about")
    btn6 = types.InlineKeyboardButton("🔴 Рефералы", callback_data="referrals")
    # Кнопка "Сайт" с WebApp
    web_app_url = "https://t.me/RCK_MAX_BOT/RentMax"
    btn7 = types.InlineKeyboardButton("🌐 Сайт", web_app=types.WebAppInfo(url=web_app_url))
    markup.add(btn1, btn2, btn3, btn4, btn5, btn6, btn7)
    
    text = (f"🌟 *Добро пожаловать в РЦК!*\n"
            f"💰 *Цена за 1 аккаунт: {get_current_price()}$*\n"
            f"🤖 *Статус бота: {bot_status} {status_emoji}*")
    
    try:
        photo_url = "https://i.ibb.co/bRW9dGvG/photo.jpg"
        response = requests.get(photo_url, timeout=5)
        if response.status_code == 200:
            bot.send_photo(user_id, response.content, caption=text, reply_markup=markup, parse_mode='Markdown')
        else:
            bot.send_message(user_id, text, reply_markup=markup, parse_mode='Markdown')
    except:
        bot.send_message(user_id, text, reply_markup=markup, parse_mode='Markdown')

# --- ГЛАВНОЕ МЕНЮ (СТАРТ) ---
@bot.message_handler(commands=['start'])
def start_command(message):
    user_id = message.chat.id
    referrer_id = None
    if len(message.text.split()) > 1:
        ref_part = message.text.split()[1]
        if ref_part.startswith('ref_'):
            try:
                referrer_id = int(ref_part.split('_')[1])
                if referrer_id == user_id:
                    referrer_id = None
            except:
                pass
    get_user(user_id, referrer_id)
    update_state(user_id, 'main')
    send_main_menu(user_id)

# --- ОБРАБОТКА КНОПОК ПОЛЬЗОВАТЕЛЯ ---
@bot.callback_query_handler(func=lambda call: call.data in ["submit_max", "balance", "withdraw", "confirm_withdraw", "cancel_withdraw", "about", "referrals", "history", "back_to_main"])
def user_callbacks(call):
    user_id = call.message.chat.id
    
    if call.data == "submit_max":
        bot_status = execute_db("SELECT value FROM config WHERE key = 'status'", fetchone=True)[0]
        if bot_status == 'не работает':
            bot.answer_callback_query(call.id, "Бот в данный момент не работает!", show_alert=True)
            return
        update_state(user_id, 'waiting_phone')
        text = ("📱 *ВВОД НОМЕРА*\n\n"
                "📝 *Вы можете отправить несколько номеров сразу (максимум 5 за раз), каждый с новой строки!*\n\n"
                "📌 *Формат:*\n"
                "*8 (999) 123-45-67*\n"
                "*+7 999 123 45 67*\n"
                "*9991234567*\n\n"
                "⚠️ *Бот автоматически отформатирует любой российский номер!*")
        bot.send_message(user_id, text, parse_mode='Markdown')
        bot.answer_callback_query(call.id)
        
    elif call.data == "balance":
        user = get_user(user_id)
        text = f"💳 *Ваш текущий баланс: {user['balance']}$*\n📊 *Сдано номеров: {user['accs_count']}*"
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🔴 Назад", callback_data="back_to_main"))
        bot.send_message(user_id, text, parse_mode='Markdown', reply_markup=markup)
        bot.answer_callback_query(call.id)
        
    elif call.data == "history":
        transactions = execute_db("SELECT type, amount, description, created_at FROM transactions WHERE user_id = ? ORDER BY created_at DESC LIMIT 10", (user_id,), fetchall=True)
        if not transactions:
            text = "📭 *История операций пуста.*"
        else:
            text = "📜 *Последние операции:*\n\n"
            for t in transactions:
                emoji = "➕" if t['type'] == 'deposit' else "➖"
                text += f"{emoji} {t['created_at'][:16]} | {t['amount']}$ | {t['description']}\n"
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🔴 Назад", callback_data="back_to_main"))
        bot.send_message(user_id, text, parse_mode='Markdown', reply_markup=markup)
        bot.answer_callback_query(call.id)
        
    elif call.data == "withdraw":
        user = get_user(user_id)
        if user['balance'] <= 0:
            bot.answer_callback_query(call.id, "Ваш баланс пуст!", show_alert=True)
            return
        bot.send_message(user_id, "💸 *Введите сумму для вывода (целое число, не более баланса):*", parse_mode='Markdown')
        update_state(user_id, 'waiting_withdraw_amount')
        bot.answer_callback_query(call.id)
        
    elif call.data == "confirm_withdraw":
        pass
        
    elif call.data == "cancel_withdraw":
        bot.delete_message(user_id, call.message.message_id)
        send_main_menu(user_id)

    elif call.data == "about":
        text = ("🔴 *О нас:*\n\nМы занимаемся скупом аккаунтов в MAX. Гарантируем выплаты, безопасность и отличного бота.\n\nУдачи с номерами!")
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🔴 Назад", callback_data="back_to_main"))
        bot.send_message(user_id, text, parse_mode='Markdown', reply_markup=markup)
        bot.answer_callback_query(call.id)

    elif call.data == "referrals":
        user = get_user(user_id)
        ref_count = execute_db("SELECT COUNT(*) FROM users WHERE referrer_id = ?", (user_id,), fetchone=True)[0]
        bot_username = bot.get_me().username
        ref_link = f"https://t.me/{bot_username}?start=ref_{user_id}"
        text = (f"👥 *Реферальная система*\n\n"
                f"🔗 *Ваша ссылка:*\n`{ref_link}`\n\n"
                f"📊 *Приглашено:* {ref_count}\n"
                f"💰 *Заработано:* {user['referral_earnings']}$\n\n"
                f"💡 *Вы получаете 3% от суммы вывода каждого реферала!*")
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🔴 Назад", callback_data="back_to_main"))
        bot.send_message(user_id, text, parse_mode='Markdown', reply_markup=markup)
        bot.answer_callback_query(call.id)

    elif call.data == "back_to_main":
        send_main_menu(user_id)

# --- ОБРАБОТКА ТЕКСТА ОТ ПОЛЬЗОВАТЕЛЯ ---
@bot.message_handler(content_types=['text'])
def handle_text(message):
    user_id = message.chat.id
    user = get_user(user_id)
    state = user['state']
    text = message.text
    
    if state == 'waiting_phone':
        lines = text.split('\n')[:5]
        valid_phones = []
        for line in lines:
            phone = format_phone(line)
            if phone:
                valid_phones.append(phone)
                execute_db("INSERT INTO queue (user_id, phone) VALUES (?, ?)", (user_id, phone), commit=True)
        if valid_phones:
            phones_str = "\n".join(valid_phones)
            bot.send_message(user_id, f"✅ *Номера приняты:*\n`{phones_str}`\n⏳ *Ожидайте оператора.*", parse_mode='Markdown')
        else:
            bot.send_message(user_id, "❌ *Ни один номер не распознан. Попробуйте снова в формате +7...*", parse_mode='Markdown')
        update_state(user_id, 'main')
        
    elif state == 'waiting_withdraw_amount':
        try:
            amount = int(text)
            if amount <= 0:
                bot.send_message(user_id, "❌ *Сумма должна быть положительным числом.*", parse_mode='Markdown')
                update_state(user_id, 'main')
                send_main_menu(user_id)
                return
            if amount > user['balance']:
                bot.send_message(user_id, f"❌ *Сумма превышает ваш баланс ({user['balance']}$).*", parse_mode='Markdown')
                update_state(user_id, 'main')
                send_main_menu(user_id)
                return
            username = get_username(user_id)
            execute_db("INSERT INTO withdrawals (user_id, amount, username, status) VALUES (?, ?, ?, 'pending')", (user_id, amount, username), commit=True)
            bot.send_message(user_id, f"✅ *Заявка на вывод {amount}$ отправлена администратору.*", parse_mode='Markdown')
            bot.send_message(ADMIN_ID, f"📢 *Новая заявка на вывод!*\n👤 @{username}\n💰 Сумма: {amount}$", parse_mode='Markdown')
            update_state(user_id, 'main')
        except ValueError:
            bot.send_message(user_id, "❌ *Введите целое число.*", parse_mode='Markdown')
            update_state(user_id, 'main')
            send_main_menu(user_id)
            
    elif state == 'waiting_code':
        req = execute_db("SELECT phone FROM queue WHERE id = ?", (user['current_phone_id'],), fetchone=True)
        if req:
            phone = req['phone']
            markup = types.InlineKeyboardMarkup(row_width=2)
            markup.add(
                types.InlineKeyboardButton("🔴 Подошло", callback_data=f"correct_{user['current_phone_id']}"),
                types.InlineKeyboardButton("🔴 Код не верный", callback_data=f"wrong_{user['current_phone_id']}")
            )
            bot.send_message(ADMIN_ID, f"📩 *Код от пользователя (номер {phone}):*\n`{text}`", reply_markup=markup, parse_mode='Markdown')
            bot.send_message(user_id, "🔄 *Код отправлен оператору.*", parse_mode='Markdown')

# --- АДМИН ПАНЕЛЬ ---
admin_state = {}

@bot.message_handler(commands=['adminownerorkssss17732'])
def admin_panel(message):
    if message.chat.id != ADMIN_ID:
        return
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("🔴 Номера (ожидают кода)", callback_data="admin_numbers"),
        types.InlineKeyboardButton("🔴 Изменить статус работы", callback_data="admin_toggle_status"),
        types.InlineKeyboardButton("🔴 Изменить цену за номер", callback_data="admin_change_price"),
        types.InlineKeyboardButton("🔴 Заявки на вывод", callback_data="admin_withdrawals"),
        types.InlineKeyboardButton("🔴 Статистика", callback_data="admin_stats"),
        types.InlineKeyboardButton("🔴 Рассылка", callback_data="admin_mailing")
    )
    bot_status = execute_db("SELECT value FROM config WHERE key = 'status'", fetchone=True)[0]
    price = get_current_price()
    bot.send_message(ADMIN_ID, f"👑 *Админ панель*\nСтатус: {bot_status}\nЦена за номер: {price}$", reply_markup=markup, parse_mode='Markdown')

@bot.callback_query_handler(func=lambda call: call.data.startswith(("admin_", "approve_", "reject_", "take_", "ready_", "correct_", "wrong_", "ignore_", "set_price_")))
def admin_callbacks(call):
    if call.message.chat.id != ADMIN_ID:
        return
    
    # Обработка установки цены
    if call.data.startswith("set_price_"):
        price = int(call.data.split('_')[2])
        set_current_price(price)
        bot.answer_callback_query(call.id, f"Цена изменена на {price}$", show_alert=True)
        admin_panel(call.message)
        return
    
    if call.data == "admin_change_price":
        markup = types.InlineKeyboardMarkup(row_width=3)
        for p in [5, 6, 7, 8, 9, 10]:
            markup.add(types.InlineKeyboardButton(f"{p}$", callback_data=f"set_price_{p}"))
        bot.edit_message_text("💰 *Выберите новую цену за 1 номер:*", chat_id=ADMIN_ID, message_id=call.message.message_id, reply_markup=markup, parse_mode='Markdown')
        bot.answer_callback_query(call.id)
        return
    
    # Обработка заявок на вывод
    if call.data.startswith("approve_") or call.data.startswith("reject_"):
        action, withdrawal_id = call.data.split('_')
        withdrawal_id = int(withdrawal_id)
        withdraw_req = execute_db("SELECT user_id, amount, status FROM withdrawals WHERE id = ?", (withdrawal_id,), fetchone=True)
        if not withdraw_req or withdraw_req['status'] != 'pending':
            bot.answer_callback_query(call.id, "Заявка уже обработана", show_alert=True)
            return
        user_id = withdraw_req['user_id']
        amount = withdraw_req['amount']
        
        if action == "approve":
            user = get_user(user_id)
            new_balance = user['balance'] - amount
            execute_db("UPDATE users SET balance = ? WHERE user_id = ?", (new_balance, user_id), commit=True)
            add_transaction(user_id, 'withdraw', amount, f"Вывод средств {amount}$")
            execute_db("UPDATE withdrawals SET status = 'approved' WHERE id = ?", (withdrawal_id,), commit=True)
            # Реферальный бонус (3%)
            referrer = execute_db("SELECT referrer_id FROM users WHERE user_id = ?", (user_id,), fetchone=True)
            if referrer and referrer['referrer_id']:
                ref_id = referrer['referrer_id']
                bonus = round(amount * 0.03, 2)
                if bonus > 0:
                    execute_db("UPDATE users SET balance = balance + ?, referral_earnings = referral_earnings + ? WHERE user_id = ?",
                               (bonus, bonus, ref_id), commit=True)
                    add_transaction(ref_id, 'deposit', bonus, f"Реферальный бонус от {user_id}")
                    try:
                        bot.send_message(ref_id, f"🎉 *Ваш реферал вывел {amount}$, вам начислено {bonus}$!*", parse_mode='Markdown')
                    except:
                        pass
            try:
                bot.send_message(user_id, f"✅ *Ваша заявка на вывод {amount}$ одобрена! Деньги будут отправлены в ближайшее время.*", parse_mode='Markdown')
            except:
                pass
            bot.answer_callback_query(call.id, "Заявка одобрена")
        else:
            execute_db("UPDATE withdrawals SET status = 'rejected' WHERE id = ?", (withdrawal_id,), commit=True)
            try:
                bot.send_message(user_id, f"❌ *Заявка на вывод {amount}$ отклонена. Баланс не списан.*", parse_mode='Markdown')
            except:
                pass
            bot.answer_callback_query(call.id, "Заявка отклонена")
        show_withdrawals(call.message)
        return
    
    if call.data == "admin_toggle_status":
        current = execute_db("SELECT value FROM config WHERE key = 'status'", fetchone=True)[0]
        new_status = "не работает" if current == "работает" else "работает"
        execute_db("UPDATE config SET value = ? WHERE key = 'status'", (new_status,), commit=True)
        bot.answer_callback_query(call.id, f"Статус изменён на {new_status}", show_alert=True)
        admin_panel(call.message)
        
    elif call.data == "admin_numbers":
        numbers = execute_db("SELECT id, phone FROM queue WHERE status = 'waiting' LIMIT 15", fetchall=True)
        if not numbers:
            bot.answer_callback_query(call.id, "Нет номеров в очереди", show_alert=True)
            return
        markup = types.InlineKeyboardMarkup(row_width=1)
        for num in numbers:
            markup.add(types.InlineKeyboardButton(f"🔴 Взять: {num['phone']}", callback_data=f"take_{num['id']}"))
        bot.send_message(ADMIN_ID, "📋 *Номера в очереди:*", reply_markup=markup, parse_mode='Markdown')
        
    elif call.data == "admin_withdrawals":
        show_withdrawals(call.message)
        
    elif call.data == "admin_stats":
        total_users = execute_db("SELECT COUNT(*) FROM users", fetchone=True)[0]
        total_withdrawn = execute_db("SELECT SUM(amount) FROM withdrawals WHERE status = 'approved'", fetchone=True)[0] or 0
        total_numbers = execute_db("SELECT SUM(accs_count) FROM users", fetchone=True)[0] or 0
        total_balance = execute_db("SELECT SUM(balance) FROM users", fetchone=True)[0] or 0
        text = (f"📊 *Статистика*\n\n"
                f"👥 Пользователей: {total_users}\n"
                f"📞 Сдано номеров: {total_numbers}\n"
                f"💰 Выплачено всего: {total_withdrawn}$\n"
                f"💎 Текущий баланс всех: {total_balance}$")
        bot.send_message(ADMIN_ID, text, parse_mode='Markdown')
        bot.answer_callback_query(call.id)
        
    elif call.data == "admin_mailing":
        bot.send_message(ADMIN_ID, "📢 *Введите текст рассылки (можно с Markdown):*", parse_mode='Markdown')
        admin_state[ADMIN_ID] = "waiting_mail_text"
        bot.answer_callback_query(call.id)
        
    # Обработка взятия номера и кода
    elif call.data.startswith("take_"):
        num_id = int(call.data.split('_')[1])
        req = execute_db("SELECT user_id, phone FROM queue WHERE id = ?", (num_id,), fetchone=True)
        if not req:
            bot.answer_callback_query(call.id, "Номер не найден")
            return
        client_id = req['user_id']
        phone = req['phone']
        execute_db("UPDATE queue SET status = 'processing' WHERE id = ?", (num_id,), commit=True)
        bot.send_message(client_id, "👨‍💻 *Оператор начал обработку, ожидайте код.*", parse_mode='Markdown')
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🔴 Готово", callback_data=f"ready_{num_id}"))
        bot.send_message(ADMIN_ID, f"📱 *Вы взяли номер {phone}.*\nНажмите 'Готово' после отправки СМС.", reply_markup=markup, parse_mode='Markdown')
        
    elif call.data.startswith("ready_"):
        num_id = int(call.data.split('_')[1])
        req = execute_db("SELECT user_id, phone FROM queue WHERE id = ?", (num_id,), fetchone=True)
        if not req:
            return
        client_id = req['user_id']
        phone = req['phone']
        execute_db("UPDATE queue SET status = 'waiting_code' WHERE id = ?", (num_id,), commit=True)
        update_state(client_id, 'waiting_code', num_id)
        bot.send_message(client_id, "📩 *Укажите код из смс (если есть пароль, введите: код пароль)*", parse_mode='Markdown')
        bot.edit_message_text(f"⏳ *Запрос кода отправлен для {phone}.*", chat_id=ADMIN_ID, message_id=call.message.message_id, parse_mode='Markdown')
        
    elif call.data.startswith("correct_"):
        num_id = int(call.data.split('_')[1])
        req = execute_db("SELECT user_id, phone FROM queue WHERE id = ?", (num_id,), fetchone=True)
        if not req:
            return
        client_id = req['user_id']
        phone = req['phone']
        price = get_current_price()
        execute_db("UPDATE users SET balance = balance + ?, accs_count = accs_count + 1 WHERE user_id = ?", (price, client_id), commit=True)
        add_transaction(client_id, 'deposit', price, f"Оплата за номер {phone}")
        execute_db("DELETE FROM queue WHERE id = ?", (num_id,), commit=True)
        update_state(client_id, 'main')
        bot.send_message(client_id, f"🎉 *Номер подтверждён! Начислено {price}$.*", parse_mode='Markdown')
        bot.edit_message_text(f"✅ *Номер {phone} оплачен ({price}$).*", chat_id=ADMIN_ID, message_id=call.message.message_id, parse_mode='Markdown')
        
    elif call.data.startswith("wrong_"):
        num_id = int(call.data.split('_')[1])
        req = execute_db("SELECT user_id FROM queue WHERE id = ?", (num_id,), fetchone=True)
        if req:
            client_id = req['user_id']
            bot.send_message(client_id, "❌ *Неверный код. Попробуйте заново.*", parse_mode='Markdown')
        bot.answer_callback_query(call.id, "Пользователь уведомлён об ошибке")

def show_withdrawals(msg):
    pending = execute_db("SELECT id, user_id, amount, username, created_at FROM withdrawals WHERE status = 'pending' ORDER BY created_at ASC", fetchall=True)
    if not pending:
        bot.edit_message_text("📭 *Нет активных заявок на вывод.*", chat_id=ADMIN_ID, message_id=msg.message_id, parse_mode='Markdown')
        return
    markup = types.InlineKeyboardMarkup(row_width=2)
    for w in pending:
        markup.add(types.InlineKeyboardButton(f"👤 @{w['username']} | {w['amount']}$ | {w['created_at'][:16]}", callback_data=f"ignore_{w['id']}"))
        markup.add(
            types.InlineKeyboardButton("✅ Одобрить", callback_data=f"approve_{w['id']}"),
            types.InlineKeyboardButton("❌ Отклонить", callback_data=f"reject_{w['id']}")
        )
    bot.edit_message_text("📋 *Заявки на вывод:*", chat_id=ADMIN_ID, message_id=msg.message_id, reply_markup=markup, parse_mode='Markdown')

# --- РАССЫЛКА (ИСПРАВЛЕНА) ---
@bot.message_handler(func=lambda message: message.chat.id == ADMIN_ID and admin_state.get(ADMIN_ID) == "waiting_mail_text")
def handle_mailing_text(message):
    text = message.text
    admin_state.pop(ADMIN_ID, None)
    users = execute_db("SELECT user_id FROM users", fetchall=True)
    if not users:
        bot.send_message(ADMIN_ID, "❌ Нет пользователей для рассылки.")
        return
    sent = 0
    failed = 0
    bot.send_message(ADMIN_ID, f"⏳ Начинаю рассылку для {len(users)} пользователей...")
    for row in users:
        try:
            bot.send_message(row['user_id'], text, parse_mode='Markdown')
            sent += 1
        except Exception as e:
            failed += 1
            print(f"Ошибка отправки пользователю {row['user_id']}: {e}")
        time.sleep(0.05)
    bot.send_message(ADMIN_ID, f"✅ Рассылка завершена!\n📨 Отправлено: {sent}\n❌ Ошибок: {failed}")

if __name__ == '__main__':
    print("Бот запущен...")
    bot.infinity_polling()