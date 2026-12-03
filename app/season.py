"""Оформление каталога в декабре и в первую неделю января."""
from datetime import date, datetime, timezone


def winter_days(today: date | None = None) -> int | None:
    today = today or datetime.now(timezone.utc).date()
    if today.month == 12:
        return (date(today.year + 1, 1, 1) - today).days
    if today.month == 1 and today.day <= 7:
        return 0
    return None


def winter_caption(lang: str) -> str:
    days = winter_days()
    if days is None:
        return ""
    if days == 0:
        return "🎄 С Новым годом!" if lang == "ru" else "🎄 Happy New Year!"
    if lang != "ru":
        return f"❄️ Winter season · {days} {'day' if days == 1 else 'days'} until New Year"
    suffix = "дней"
    if not 11 <= days % 100 <= 14:
        if days % 10 == 1:
            suffix = "день"
        elif 2 <= days % 10 <= 4:
            suffix = "дня"
    return f"❄️ Зимний сезон · до Нового года {days} {suffix}"
