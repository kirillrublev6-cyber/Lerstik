# ============================================
# НАСТРОЙКИ БОТА FUNMINE
# ============================================

class Config:
    # ========== ФОРМАТИРОВАНИЕ ЧИСЕЛ ==========
    @classmethod
    def format_number(cls, num):
        return f"{num:,}".replace(",", " ")
    
    # ========== ФЕРМЫ ==========
    FARMS = {
        "berry": {"name": "🍓 Ягодная ферма", "price": 20000, "income": 5000, "hours": 6},
        "shulker": {"name": "📦 Ферма шалкеров", "price": 50000, "income": 8000, "hours": 6},
        "cocoa": {"name": "🍫 Ферма какао-бобов", "price": 70000, "income": 12000, "hours": 6},
        "growth": {"name": "🌱 Ферма нароста", "price": 100000, "income": 18000, "hours": 6},
        "chorus": {"name": "🌀 Ферма хорусов", "price": 150000, "income": 20000, "hours": 6},
        "wheat": {"name": "🌾 Ферма пшеницы", "price": 200000, "income": 25000, "hours": 6},
        "mobs": {"name": "👾 Ферма мобов", "price": 300000, "income": 35000, "hours": 6},
        "beacon": {"name": "✨ Ферма маяков", "price": 1000000, "income": 250000, "hours": 6},
        "cactus": {"name": "🌵 Ферма кактусов", "price": 3000000, "income": 400000, "hours": 6},
        "villager": {"name": "🏘️ Ферма жителей", "price": 5000000, "income": 700000, "hours": 6},
        "gunpowder": {"name": "💥 Ферма пороха", "price": 8000000, "income": 1000000, "hours": 6},
        "sugar_cane": {"name": "🎋 Ферма тростника", "price": 10000000, "income": 1200000, "hours": 6},
        "melon": {"name": "🍉 Ферма арбузов", "price": 15000000, "income": 1700000, "hours": 6}
    }
    
    FARM_ORDER = ["berry", "shulker", "cocoa", "growth", "chorus", "wheat", 
                  "mobs", "beacon", "cactus", "villager", "gunpowder", 
                  "sugar_cane", "melon"]
    
    # ========== ЕЖЕДНЕВНЫЙ БОНУС ==========
    DAILY_BONUS_MIN = 5000
    DAILY_BONUS_MAX = 15000
    
    @classmethod
    def get_daily_bonus(cls):
        import random
        return random.randint(cls.DAILY_BONUS_MIN, cls.DAILY_BONUS_MAX)
    
    # ========== РЕФЕРАЛЬНАЯ СИСТЕМА ==========
    REFERRAL_BONUS = 500000
    
    # ========== ВЫВОД СРЕДСТВ ==========
    MIN_WITHDRAW = 50000000
    
    @classmethod
    def get_withdraw_progress(cls, balance):
        if balance >= cls.MIN_WITHDRAW:
            return "✅ Вывод доступен!"
        percent = (balance / cls.MIN_WITHDRAW) * 100
        needed = cls.MIN_WITHDRAW - balance
        return f"📊 {percent:.1f}% (нужно еще {cls.format_number(needed)} монет)"
    
    # ========== ЗАДАНИЯ НА ПОДПИСКУ ==========
    # Здесь ты можешь добавлять, удалять или изменять задания
    # username - имя канала без @ (для проверки подписки)
    # reward - награда в монетах
    TASKS = [
        {
            "name": "FunMine - Зарабатывай монеты",
            "url": "https://t.me/FunMineTime",
            "username": "FunMineTime",
            "reward": 500000
        },
    ]