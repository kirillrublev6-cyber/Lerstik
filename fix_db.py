import sqlite3

conn = sqlite3.connect('funtime_bot.db')
c = conn.cursor()

try:
    c.execute("ALTER TABLE users ADD COLUMN last_daily TIMESTAMP")
    print("✅ Столбец last_daily добавлен!")
except sqlite3.OperationalError as e:
    if "duplicate column name" in str(e):
        print("ℹ️ Столбец last_daily уже существует")
    else:
        print(f"❌ Ошибка: {e}")

conn.commit()
conn.close()
print("✅ Готово!")