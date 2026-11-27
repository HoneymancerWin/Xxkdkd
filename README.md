# Бот-магазин CLAUDE × CODEX

Telegram-бот: каталог с картинками, товары с ценой в $ и ₽ и акцией, оплата USDT (Crypto Bot / xRocket, автоматически)
или по QR (СБП, чек подтверждает менеджер), промокоды, бонусы и реферальная программа, чат с менеджером прямо в боте,
профиль, заказы, два языка. **Несколько ботов** в одном процессе с общим каталогом и заказами.
Всё меняется прямо в боте командой `/admin` — без правки кода.

## Запуск (Ubuntu)
```bash
apt install -y python3 python3-venv git
git clone https://github.com/HoneymancerWin/Xxkdkd.git /opt/shopbot
cd /opt/shopbot
python3 -m venv venv && venv/bin/pip install -r requirements.txt
cp .env.example .env && nano .env      # BOT_TOKENS, ADMIN_IDS, токены оплаты
venv/bin/python main.py
```

Автозапуск — `/etc/systemd/system/shopbot.service`:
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
journalctl -u shopbot -f
```

## Админка (`/admin`)
- **Меню каталога** — в любом пункте: ✏️ название, 📝 текст, 🖼 фото, 🔗 ссылка, 💲 цена ($ до скидки), ➕ кнопка, ⬆️ порядок, 🗑 удалить, 👁 как у клиента.
- **Цены, акция, рефералка** — % акции и до какого числа, курс ₽ за $1, % рефералки, ник менеджера.
- **Промокоды** — добавить (`SALE20 20`) и удалить.
- **Кнопки и тексты** — все подписи и сообщения бота.
- **QR для оплаты** — загрузить картинку QR (включает оплату по СБП).
- **Заказы** — список, подтвердить/отменить оплату, отметить выполненным.
- **Чат с менеджером** — сообщения клиентов приходят админам; ответьте **реплаем** на сообщение — ответ уйдёт клиенту.

База и загруженные фото — папка `data/`. Делайте её копию время от времени.
