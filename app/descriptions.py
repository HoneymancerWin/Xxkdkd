"""Описания исходных товаров. Тексты из админки имеют приоритет."""
from .db import L

DESCRIPTIONS = {
    "Готовый аккаунт PRO": L("Готовый аккаунт Claude с подпиской PRO.", "A ready Claude account with a PRO subscription."),
    "Готовый аккаунт MAX": L("Готовый аккаунт Claude с подпиской MAX.", "A ready Claude account with a MAX subscription."),
    "Обучение работе с Claude": L("Обучение работе с Claude на ваших задачах: выбор модели, работа с файлами и составление запросов.",
                                 "Learn to use Claude for your tasks, choose models, work with files, and write prompts."),
    "Разбор и улучшение промптов": L("Разберём ваши запросы и предложим формулировки под нужный результат.",
                                     "We review your prompts and suggest wording for the results you need."),
    "Настройка аккаунта и PRO": L("Помощь с первоначальной настройкой вашего аккаунта Claude и оформлением PRO.",
                                  "Help with initial setup of your Claude account and its PRO subscription."),
    "Настройка аккаунта и MAX": L("Помощь с первоначальной настройкой вашего аккаунта Claude и оформлением MAX.",
                                  "Help with initial setup of your Claude account and its MAX subscription."),
    "Оформление PRO": L("Помощь с оформлением подписки PRO на вашем аккаунте Claude.",
                        "Help setting up PRO on your Claude account."),
    "Оформление MAX": L("Помощь с оформлением подписки MAX на вашем аккаунте Claude.",
                        "Help setting up MAX on your Claude account."),
    "Продление PRO": L("Помощь с продлением подписки PRO на ваш аккаунт Claude.", "Help renewing PRO on your Claude account."),
    "Продление MAX": L("Помощь с продлением официальной MAX-подписки на ваш аккаунт.",
                       "Help renewing the official MAX subscription on your account."),
    "Настройка Claude Team": L("Помощь с оформлением официальной подписки Claude Team для вашей команды и настройкой рабочего пространства: "
                               "приглашения участников, роли, базовые правила.",
                               "Help setting up the official Claude Team subscription and workspace: invitations, roles, and basic rules."),
    "Помощь с API-ключом": L("Консультация по созданию и безопасному использованию API-ключа в вашем собственном аккаунте.",
                              "Advice on creating and safely using an API key in your own account."),
    "Консультация по Claude": L("Индивидуальная консультация: выбор тарифа и модели, настройка Claude под ваши задачи.",
                               "Personal consultation on plans, models, and setting up Claude for your tasks."),
    "Разбан": L("Помощь с восстановлением доступа к аккаунту.", "Help recovering access to an account."),
}

for plan in ("Go", "Plus", "Pro", "Pro ×2 лимиты", "Pro MAX", "Business Standard", "Business Premium"):
    english = "Pro ×2 limits" if plan == "Pro ×2 лимиты" else plan
    DESCRIPTIONS[f"Codex · {plan}"] = L(f"Помощь с оформлением тарифа {plan} для Codex.",
                                         f"Help setting up the {english} plan for Codex.")
