# Бот-магазин подписок на нейросети

Telegram-бот: каталог (Claude, Codex и др.), тарифы, заказы, профиль, связь с менеджером, два языка (RU/EN).
Можно запустить **несколько ботов сразу** (токены через запятую): каталог и заказы у них общие.
**Все кнопки, тексты, фото и цены меняются прямо в боте** командой `/admin` — без правки кода.

## Структура меню (стартовая, всё можно поменять)
- Нижняя панель: **Каталог · Мои заказы · Профиль · Помощь менеджера**
- Каталог (фото + текст): Claude · Codex · Весь каталог · Отзывы · Вопросы и гарантии · Поменять язык · Помощь менеджера
  - Claude: Готовые аккаунты · Настройка аккаунта · Обучение · Подписки · Далее ➡️
    - Готовые аккаунты: Тариф 1 · Тариф 2 (с ценой и кнопкой «Купить»)
    - Далее: Услуги · Назад

## Запуск (Ubuntu)
```bash
apt install -y python3 python3-venv git
git clone https://github.com/HoneymancerWin/Xxkdkd.git /opt/shopbot
cd /opt/shopbot
python3 -m venv venv && venv/bin/pip install -r requirements.txt
cp .env.example .env && nano .env      # BOT_TOKENS (через запятую) и ADMIN_IDS
venv/bin/python main.py
```

Автозапуск — файл `/etc/systemd/system/shopbot.service`:
```ini
[Unit]
Description=Shop bot
After=network-online.target

[Service]
WorkingDirectory=/opt/shopbot
ExecStart=/opt/shopbot/venv/bin/python main.py
Restart=always

[Install]
WantedBy=multi-user.target
```
```bash
systemctl daemon-reload && systemctl enable --now shopbot
```

## Админка
`/admin` в боте (только для ID из `ADMIN_IDS`):
- **Меню каталога** — заходите в любой пункт: ✏️ название, 📝 текст, 🖼 фото, 🔗 ссылка, 💰 цена, ➕ новая кнопка, ⬆️ порядок, колонки, 🗑 удалить, 👁 как видит клиент.
- **Кнопки и тексты** — подписи нижней панели, «Назад», «Купить», приветствие, ник менеджера и др.
- **Заказы** — последние заказы.
- **Язык редактирования** — переключите на EN, чтобы заполнить английские подписи и тексты.

База — `data/shop.db`. Делайте её копию время от времени.
