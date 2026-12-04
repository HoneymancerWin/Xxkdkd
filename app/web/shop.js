"use strict";

const telegram = window.Telegram?.WebApp;
const field = id => document.getElementById(id);
const pages = ["catalog", "orders", "profile"];
const categories = ["all", "subscriptions", "accounts", "other"];
const serviceNames = {claude: "Claude", codex: "Codex"};
const labels = {
  catalog: ["Каталог", "Catalog"], orders: ["Заказы", "Orders"], profile: ["Профиль", "Profile"],
  all: ["Все", "All"], subscriptions: ["Подписки", "Subscriptions"], accounts: ["Аккаунты", "Accounts"],
  other: ["Другое", "Other"], search: ["Поиск по каталогу", "Search catalog"],
  support: ["Поддержка", "Support"], help: ["Помочь с выбором?", "Need help choosing?"],
  helpText: ["Менеджер подберёт тариф под задачу", "Ask a manager about the right plan"],
  independent: ["Независимый сервис, не связан с Anthropic и OpenAI.", "Independent service, unaffiliated with Anthropic and OpenAI."],
  reviews: ["Отзывы", "Reviews"], allReviews: ["Все отзывы", "All reviews"], faq: ["Вопросы", "Questions"],
  client: ["Клиент", "Customer"], leaveReview: ["Оставить отзыв", "Leave a review"],
  archive: ["Отзывы из переписки с клиентами отмечены значком 💬.", "💬 marks reviews from customer conversations outside this bot."],
  screenshot: ["Скриншот отзыва", "Review screenshot"],
  buy: ["Купить", "Buy"], unavailable: ["Способ оплаты недоступен. Напишите менеджеру.", "Payment unavailable. Contact support."],
  openInBot: ["Откройте магазин из Telegram.", "Open the shop in Telegram."],
  loadError: ["Не удалось загрузить магазин.", "The shop could not load."], retry: ["Повторить", "Retry"],
  nothing: ["Ничего не найдено.", "No results."], emptyOrders: ["У вас пока нет заказов.", "You have no orders yet."],
  emptyFilter: ["Здесь пока нет заказов.", "No orders in this category yet."],
  toCatalog: ["В каталог", "Browse catalog"], receipt: ["Отправить чек", "Send receipt"],
  awaiting_details: ["Ожидает выдачи", "Awaiting payment details"],
  waitingQr: ["Менеджер пришлёт QR-код в чат с ботом.", "A manager will send the QR code in the bot chat."],
  waitingCard: ["Менеджер пришлёт реквизиты в чат с ботом.", "A manager will send the bank details in the bot chat."],
  waitingUsdt: ["Менеджер пришлёт адрес кошелька и сеть в чат с ботом.", "A manager will send the wallet address and network in the bot chat."],
  pending: ["Ожидает оплаты", "Awaiting payment"], review: ["Проверка оплаты", "Under review"],
  paid: ["Оплачен", "Paid"], done: ["Выполнен", "Completed"], cancelled: ["Отменён", "Cancelled"],
  bonus: ["Бонусный баланс", "Bonus balance"], friends: ["Приглашено друзей", "Friends invited"],
  invite: ["Пригласи друга", "Invite a friend"], refText: ["от оплаты друга начисляется бонусами.", "of your friend's payment is added as bonuses."],
  referral: ["Реферальная ссылка", "Referral link"], copy: ["Копировать", "Copy"],
  copied: ["Скопировано", "Copied"], share: ["Поделиться", "Share"],
  close: ["Закрыть", "Close"], back: ["Назад", "Back"],
  noInfo: ["Уточните детали у менеджера.", "Ask a manager for details."], description: ["Описание", "Description"],
  subscription: ["Подписка", "Subscription"], account: ["Аккаунт", "Account"], service: ["Услуга", "Service"],
  delivery: ["Выдача", "Delivery"], guarantee: ["Гарантии", "Guarantees"],
  deliverySmall: ["В чате с менеджером", "In the manager chat"],
  guaranteeSmall: ["Поддержка в чате", "Support in chat"], payment: ["Оплата", "Payment"],
  qr: ["СБП · рубли", "SBP · RUB"], card: ["Реквизиты", "Bank details"], usdt: ["USDT", "USDT"],
  qrTitle: ["Оплата по СБП", "Pay through SBP"], cardTitle: ["Перевод по реквизитам", "Bank transfer"],
  usdtTitle: ["Перевод в USDT", "Pay with USDT"],
  confirmedBy: ["Подтверждает менеджер", "Confirmed by a manager"],
  confirmedText: ["После оплаты отправьте чек в чат с ботом. Менеджер проверит платёж.", "Send the receipt in the bot chat. A manager will verify your payment."],
  confirmUsdt: ["После перевода отправьте TXID или скриншот в чат с ботом. Менеджер проверит платёж.",
    "Send the transaction ID or a screenshot in the bot chat. A manager will verify the payment."],
  how: ["Как это проходит", "How it works"], contact: ["Связь", "Contact"], work: ["Выполнение", "Delivery"],
  confirmation: ["Подтверждение", "Confirmation"],
  howPay: ["Выберите способ оплаты и пришлите чек через бота.", "Select a payment method and send your receipt through the bot."],
  howContact: ["После проверки оплаты менеджер напишет вам в Telegram.", "After payment verification, a manager will message you in Telegram."],
  howWork: ["Менеджер выполнит заказ и сообщит, когда всё будет готово.", "The manager fulfills the order and lets you know when it is ready."],
  howConfirm: ["Вы проверяете результат, заказ закрывается.", "Check the result and the order is closed."],
  rating: ["рейтинг", "rating"], order: ["Заказ", "Order"], promo: ["Промокод", "Promo code"],
  apply: ["Ввести", "Apply"], applied: ["Применён", "Applied"], promo_bad: ["Такого промокода нет.", "Unknown promo code."],
  discount: ["Скидка", "Discount"], useBonus: ["Списать бонусы", "Use bonuses"], total: ["Итого", "Total"],
  placeQr: ["Оформить по СБП", "Place SBP order"], placeCard: ["Оформить перевод", "Place transfer order"],
  placeUsdt: ["Оформить в USDT", "Place USDT order"],
  placing: ["Создаём заказ…", "Placing order…"], quoting: ["Считаем итог…", "Calculating total…"],
  orderError: ["Не удалось оформить заказ. Попробуйте ещё раз.", "Could not place the order. Try again."],
  no_payment_admin: ["Для выдачи оплаты ещё не назначен администратор. Напишите в поддержку.", "No payment manager is configured yet. Contact support."],
  price_changed: ["Сумма изменилась. Проверьте итог.", "The amount changed. Check the new total."],
  active: ["Активные", "Active"], completed: ["Завершённые", "Completed"],
  orderCount: ["Всего заказов", "Total orders"], orderPaid: ["Оплачено", "Paid"],
  qrOpen: ["Открыть QR в боте", "Open QR in the bot"], cardOpen: ["Открыть реквизиты в боте", "Open bank details in the bot"],
  usdtOpen: ["Открыть кошелёк в боте", "Open wallet details in the bot"],
  usdtReceipt: ["Отправить TXID или скриншот", "Send TXID or screenshot"],
  orderHelp: ["Написать менеджеру по заказу", "Message a manager about the order"],
};
let shop = {};
let language = 0;
let page = "catalog";
let service = "claude";
let category = "all";
let orderFilter = "all";
let searchOpen = false;
const sheets = [];

const tr = key => labels[key]?.[language] ?? key;
const usd = value => new Intl.NumberFormat("en-US", {style: "currency", currency: "USD"}).format(value);
const paymentAmount = (value, method) => method === "usdt" ? `${value.toFixed(2)} USDT` : usd(value);
const paymentLabels = {
  qr: {waiting: "waitingQr", place: "placeQr", open: "qrOpen", proof: "receipt", confirmation: "confirmedText"},
  card: {waiting: "waitingCard", place: "placeCard", open: "cardOpen", proof: "receipt", confirmation: "confirmedText"},
  usdt: {waiting: "waitingUsdt", place: "placeUsdt", open: "usdtOpen", proof: "usdtReceipt", confirmation: "confirmUsdt"},
};
const rub = value => `${String(value).replace(/\B(?=(\d{3})+(?!\d))/g, " ")} ₽`;

function element(tag, className = "", text = "") {
  const node = document.createElement(tag);
  node.className = className;
  if (text) node.textContent = text;
  return node;
}

function button(text, onClick, className = "") {
  const node = element("button", className, text);
  node.type = "button";
  node.addEventListener("click", onClick);
  return node;
}

function icon(name, tile = false) {
  const glyph = element("span", `icon i-${name}`);
  glyph.setAttribute("aria-hidden", "true");
  if (!tile) return glyph;
  const wrapper = element("span", "icon-tile");
  wrapper.append(glyph);
  return wrapper;
}

function botLink(action) {
  return shop.bot ? `https://t.me/${shop.bot}?start=${encodeURIComponent(action)}` : "";
}

function openTelegram(url) {
  if (telegram?.initData && telegram.openTelegramLink) telegram.openTelegramLink(url);
  else window.location.href = url;
}

function botAction(action) {
  const url = botLink(action);
  if (url) openTelegram(url);
  else showSheet(tr("support"), [element("p", "notice", tr("openInBot"))]);
}

function displaySheet() {
  const sheet = sheets.at(-1);
  const close = field("dialog-close");
  const action = field("dialog-action");
  const back = sheets.length > 1;
  close.replaceChildren(icon(back ? "back" : "close"));
  close.setAttribute("aria-label", tr(back ? "back" : "close"));
  action.hidden = !sheet.action;
  action.onclick = sheet.action?.run || null;
  if (sheet.action) {
    action.replaceChildren(icon(sheet.action.icon));
    action.setAttribute("aria-label", sheet.action.label);
  }
  field("dialog-title").textContent = sheet.title;
  field("dialog-body").replaceChildren(...sheet.body);
  field("dialog-footer").replaceChildren(...sheet.footer);
  field("dialog-footer").hidden = !sheet.footer.length;
  const dialog = field("details");
  if (!dialog.open) {
    dialog.showModal();
    telegram?.BackButton?.show();
  }
  field("dialog-body").scrollTop = sheet.scroll;
  close.focus({preventScroll: true});
}

function showSheet(title, body, footer = [], action = null) {
  if (sheets.length) sheets.at(-1).scroll = field("dialog-body").scrollTop;
  sheets.push({title, body, footer, action, scroll: 0});
  displaySheet();
}

function goBack() {
  if (sheets.length <= 1) field("details").close();
  else {
    sheets.pop();
    displaySheet();
  }
}

function selectPage(next) {
  page = next;
  renderPage();
  window.scrollTo(0, 0);
}

function renderPage() {
  const catalog = page === "catalog";
  const title = field("page-title");
  title.textContent = tr(page);
  title.classList.toggle("winter", catalog && Boolean(shop.winter_caption));
  title.title = catalog ? shop.winter_caption : "";
  for (const section of pages) field(section).hidden = page !== section;
  field("search-toggle").style.visibility = catalog ? "visible" : "hidden";
  field("search-field").hidden = !catalog || !searchOpen;
  field("navigation").replaceChildren(...pages.map(name => {
    const item = button("", () => selectPage(name));
    item.append(icon(name, true), element("span", "", tr(name)));
    if (name === page) item.setAttribute("aria-current", "page");
    return item;
  }));
  if (catalog) renderCatalog();
  if (page === "orders") renderOrders();
  if (page === "profile") renderProfile();
}

function filterButton(name, label, active, onClick) {
  const item = button(label, () => {
    onClick();
    field(name)?.focus({preventScroll: true});
  });
  item.id = name;
  item.setAttribute("aria-pressed", String(active));
  return item;
}

function renderCatalog() {
  field("services").replaceChildren(...Object.entries(serviceNames).map(([name, label]) =>
    filterButton(`service-${name}`, label, service === name, () => {
      service = name;
      category = "all";
      renderCatalog();
    })));
  field("categories").hidden = service === "codex";
  field("categories").replaceChildren(...categories.map(name =>
    filterButton(`category-${name}`, tr(name), category === name, () => {
      category = name;
      renderCatalog();
    })));
  const perks = [
    ["payment", shop.payment_methods.map(name => tr(name)).join(" / "), "card",
      () => showSheet(tr("payment"), [paymentSteps(shop.payment_methods[0])])],
    ["delivery", tr("deliverySmall"), "chat", () => showSheet(tr("delivery"), [timeline()])],
    ["guarantee", tr("guaranteeSmall"), "shield", showFaq],
  ];
  field("perks").replaceChildren(...perks.map(([title, caption, glyph, click]) => {
    const link = button("", click);
    link.append(icon(glyph), element("strong", "", tr(title)), element("small", "", caption));
    return link;
  }));
  const supportText = element("span", "item-text");
  supportText.append(element("strong", "", tr("help")), element("small", "", tr("helpText")));
  field("catalog-support").replaceChildren(icon("chat", true), supportText);
  field("independent").textContent = tr("independent");
  renderProducts();
}

function itemType(item) {
  return {subscriptions: "subscription", accounts: "account"}[item.category] || "service";
}

function renderProducts() {
  const query = field("query").value.trim().toLocaleLowerCase();
  const matches = shop.items.filter(item => item.service === service
    && (category === "all" || item.category === category)
    && `${item.name} ${item.description}`.toLocaleLowerCase().includes(query));
  const target = field("products");
  if (!matches.length) {
    target.replaceChildren(element("p", "notice", tr("nothing")));
    return;
  }
  target.replaceChildren(...matches.map(item => {
    const row = button("", () => showProduct(item), `product ${item.service}`);
    const text = element("span", "item-text");
    text.append(element("strong", "", item.name), element("small", "", item.description || tr(itemType(item))));
    const prices = element("span", "prices");
    prices.append(element("strong", "", usd(item.usd)), element("small", "", `≈ ${item.rub} ₽`));
    const glyph = {subscription: "spark", account: "card", service: "bolt"}[itemType(item)];
    row.append(icon(glyph, true), text, prices);
    return row;
  }));
}

function section(title, content, action) {
  const body = element("section", "sheet-section");
  const header = element("div", "section-head");
  header.append(element("h3", "", title));
  if (action) header.append(action);
  body.append(header, content);
  return body;
}

function rating() {
  const entries = shop.info.reviews;
  return entries.length ? (entries.reduce((sum, entry) => sum + entry.stars, 0) / entries.length).toFixed(1) : "—";
}

function timeline() {
  const list = element("ol", "panel timeline");
  for (const [title, description] of [["payment", "howPay"], ["contact", "howContact"], ["work", "howWork"], ["confirmation", "howConfirm"]]) {
    const item = element("li");
    item.append(element("strong", "", tr(title)), element("p", "muted", tr(description)));
    list.append(item);
  }
  return list;
}

function reviewList(entries, showScreenshots = false) {
  const list = element("div", "panel review-list");
  for (const entry of entries) {
    const card = element("article", "review-card");
    const header = element("header");
    const date = element("time", "muted", entry.date);
    date.dateTime = entry.date;
    header.append(element("strong", "", tr("client") + (entry.archive ? " · 💬" : "")), date);
    const stars = element("p", "stars", "★".repeat(entry.stars) + "☆".repeat(5 - entry.stars));
    stars.setAttribute("aria-label", `${entry.stars}/5`);
    card.append(header, stars, element("p", "muted", entry.text));
    if (showScreenshots && entry.screenshot) {
      card.append(button(tr("screenshot"), () => {
        const image = element("img", "review-image");
        image.src = "./art/review-screenshot.png";
        image.alt = tr("screenshot");
        showSheet(tr("screenshot"), [image]);
      }, "text-link"));
    }
    list.append(card);
  }
  return list;
}

function showReviews() {
  const entries = shop.info.reviews;
  const body = [reviewList(entries, true), element("p", "archive-note muted", tr("archive"))];
  if (shop.info.reviews_intro) body.unshift(element("p", "notice", shop.info.reviews_intro));
  const footer = shop.bot ? [button(tr("leaveReview"), () => botAction("review"), "primary")] : [];
  showSheet(`${tr("reviews")} · ${entries.length}`, body, footer);
}

function faq() {
  const box = element("div", "panel faq");
  for (const entry of shop.info.faq || []) {
    const question = element("details");
    question.append(element("summary", "", entry.title), element("p", "muted", entry.text));
    box.append(question);
  }
  return box.childElementCount ? box : element("p", "notice", tr("noInfo"));
}

function showFaq() {
  showSheet(tr("faq"), [faq()]);
}

function showProduct(item) {
  const type = itemType(item);
  const art = element("img", "product-art");
  art.alt = "";
  art.src = `./art/${type === "service" ? "service" : "subscription"}.png`;
  const title = element("div", "title-block");
  title.append(element("h3", "", item.name), element("small", "", `${serviceNames[item.service]} · ${tr(type)}`));
  const methods = shop.payment_methods.map(name => tr(name)).join(" · ");
  if (methods) {
    title.append(document.createElement("br"));
    const chip = element("span", "chip");
    chip.append(icon("card"), document.createTextNode(methods));
    title.append(chip);
  }
  const price = element("div", "panel price-block");
  price.append(element("strong", "", usd(item.usd)), element("small", "", `≈ ${item.rub} ₽`));
  const stats = button("", showReviews, "panel rate-stats");
  for (const [value, label] of [[rating(), "rating"], [String(shop.info.reviews.length), "reviews"]]) {
    const stat = element("span");
    stat.append(element("strong", "", value), element("small", "", tr(label)));
    stats.append(stat);
  }
  const body = [art, title, price, stats];
  if (item.description) body.push(section(tr("description"), element("p", "panel", item.description)));
  body.push(section(tr("how"), timeline()),
    section(tr("reviews"), reviewList(shop.info.reviews.slice(0, 3)), button(tr("allReviews"), showReviews, "text-link")),
    section(tr("faq"), faq()));

  const share = shop.bot && {icon: "share", label: tr("share"), run: () => {
    openTelegram(`https://t.me/share/url?url=${encodeURIComponent(botLink(`item_${item.id}`))}`);
  }};
  const buy = button(`${tr("buy")} · ${usd(item.usd)}`, () => {
    if (!shop.profile || !methods) {
      showSheet(tr("payment"), [element("p", "notice", tr(shop.profile ? "unavailable" : "openInBot"))]);
    } else {
      showCheckout(item);
    }
  }, "primary");
  showSheet(tr(type), body, [buy], share);
}

function paymentSteps(method) {
  if (!method) return element("p", "notice", tr("unavailable"));
  const {waiting, confirmation} = paymentLabels[method];
  const steps = element("div", "panel method-steps");
  for (const [title, text, glyph] of [[`${method}Title`, waiting, "card"], ["confirmedBy", confirmation, "shield"]]) {
    const row = element("article");
    const details = element("div");
    details.append(element("strong", "", tr(title)), element("p", "muted", tr(text)));
    row.append(icon(glyph), details);
    steps.append(row);
  }
  return steps;
}

function checkoutSummary(item, quote, method) {
  const summary = element("div", "panel checkout-summary");
  summary.append(element("span", "eyebrow", tr("order")));
  const lines = [[item.name, usd(quote.base)]];
  if (quote.discount) lines.push([tr("discount"), `−${usd(quote.discount)}`]);
  if (quote.bonus) lines.push([tr("bonus"), `−${usd(quote.bonus)}`]);
  lines.push([tr("total"), paymentAmount(quote.usd, method)]);
  for (const [label, value] of lines) {
    const total = label === tr("total");
    const row = element("div", `summary-row${total ? " total" : ""}`);
    row.append(element("span", "", label), element(total ? "strong" : "span", "", value));
    summary.append(row);
  }
  if (quote.rub !== null) summary.append(element("small", "rubles", `≈ ${rub(quote.rub)}`));
  return summary;
}

async function requestApi(route, payload) {
  const headers = {};
  if (telegram?.initData) headers["X-Telegram-Init-Data"] = telegram.initData;
  if (payload) headers["Content-Type"] = "application/json";
  const response = await fetch(`./api/${route}`, {
    method: payload ? "POST" : "GET",
    headers, cache: "no-store",
    body: payload ? JSON.stringify(payload) : undefined,
  });
  if (response.status === 401) throw new Error("openInBot");
  if (response.ok) return response.json();
  const error = await response.json().catch(() => ({}));
  throw Object.assign(new Error(error.error || (route === "storefront" ? "loadError" : "orderError")), error);
}

function showCheckout(item) {
  let quote;
  let method = shop.payment_methods[0];
  let pending = false;
  let requestId = crypto.randomUUID();
  const methods = element("div", "segments");
  const steps = element("div");
  const summary = element("div");
  const error = element("p", "form-error");
  error.setAttribute("role", "status");
  const promo = element("input");
  promo.placeholder = tr("promo");
  promo.value = shop.profile.promo;
  promo.maxLength = 80;
  promo.autocomplete = "off";
  promo.setAttribute("aria-label", tr("promo"));
  const bonus = element("input");
  bonus.type = "checkbox";
  bonus.checked = shop.profile.use_bonus && shop.profile.bonus > 0;
  const place = button("", async () => {
    if (pending || !quote) return;
    if (signature() !== quotedOptions) {
      await refreshQuote();
      return;
    }
    setBusy(true, "placing");
    showError("");
    try {
      const order = await requestApi("orders", {...options(), request_id: requestId, expected: quote});
      shop.orders = [order, ...shop.orders.filter(entry => entry.id !== order.id)];
      updateTotals();
      orderFilter = "all";
      field("details").close();
      selectPage("orders");
    } catch (problem) {
      if (problem.quote) setQuote(problem.quote);
      showError(problem.message);
    } finally {
      setBusy(false);
    }
  }, "primary");
  let quotedOptions;

  function options() {
    return {item: item.id, method, promo: promo.value.trim(), use_bonus: bonus.checked};
  }

  function signature() {
    return JSON.stringify(options());
  }

  function showError(key) {
    error.textContent = key ? tr(labels[key] ? key : "orderError") : "";
    error.hidden = !key;
  }

  function setQuote(value) {
    quote = value;
    quotedOptions = signature();
    summary.replaceChildren(checkoutSummary(item, quote, method));
  }

  function updateButtons() {
    steps.replaceChildren(paymentSteps(method));
    methods.replaceChildren(...shop.payment_methods.map(name =>
      filterButton(`method-${name}`, tr(name), method === name, () => {
        if (pending || method === name) return;
        method = name;
        updateButtons();
        refreshQuote();
      })));
  }

  function setBusy(busy, state) {
    pending = busy;
    place.disabled = busy || !quote;
    promo.disabled = apply.disabled = bonus.disabled = busy;
    methods.querySelectorAll("button").forEach(control => { control.disabled = busy; });
    const amount = quote ? ` · ${paymentAmount(quote.usd, method)}` : "";
    place.textContent = state ? tr(state) : tr(paymentLabels[method].place) + amount;
    apply.textContent = quote?.discount && quotedOptions === signature() ? tr("applied") : tr("apply");
  }

  async function refreshQuote() {
    if (pending) return;
    setBusy(true, "quoting");
    showError("");
    try {
      setQuote(await requestApi("quote", options()));
      requestId = crypto.randomUUID();
    } catch (problem) {
      quote = null;
      summary.replaceChildren();
      showError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  const form = element("form", "panel promo-row");
  const promoLabel = element("label");
  promoLabel.append(icon("tag"), promo);
  const apply = button(tr("apply"), refreshQuote, "text-link");
  form.append(promoLabel, apply);
  form.onsubmit = event => {
    event.preventDefault();
    refreshQuote();
  };
  promo.addEventListener("input", () => {
    apply.textContent = tr("apply");
  });
  const bonusLabel = element("label", "bonus-toggle");
  bonusLabel.append(bonus, document.createTextNode(`${tr("useBonus")} · ${usd(shop.profile.bonus)}`));
  bonusLabel.hidden = !shop.profile.bonus;
  bonus.onchange = refreshQuote;
  updateButtons();
  showSheet(tr("payment"), [methods, steps, form, bonusLabel, error, summary],
    [place, element("p", "independent", tr("independent"))],
    {icon: "support", label: tr("support"), run: () => botAction("support")});
  refreshQuote();
}

function updateTotals() {
  shop.totals = {
    count: shop.orders.length,
    paid: shop.orders.filter(order => ["paid", "done"].includes(order.status)).reduce((sum, order) => sum + order.usd, 0),
  };
}

function statsCard(pairs) {
  const stats = element("div", "stats");
  for (const [label, value] of pairs) {
    const card = element("div", "page-card");
    card.append(element("small", "eyebrow", tr(label)), element("strong", "", value));
    stats.append(card);
  }
  return stats;
}

function renderOrders() {
  const target = field("orders");
  if (!shop.profile) {
    target.replaceChildren(element("p", "notice", tr("openInBot")));
    return;
  }
  const controls = element("div", "segments");
  for (const name of ["all", "active", "completed"]) {
    controls.append(filterButton(`order-filter-${name}`, tr(name), orderFilter === name, () => {
      orderFilter = name;
      renderOrders();
    }));
  }
  const totals = statsCard([["orderCount", String(shop.totals.count)], ["orderPaid", usd(shop.totals.paid)]]);
  const list = element("div", "orders-list");
  const entries = shop.orders.filter(order => {
    const completed = ["done", "cancelled"].includes(order.status);
    return orderFilter === "all" || (orderFilter === "completed" ? completed : !completed);
  });
  for (const order of entries) {
    const card = element("article", "order");
    const heading = element("header");
    const details = element("div");
    const date = new Intl.DateTimeFormat(language ? "en" : "ru").format(new Date(order.created_at * 1000));
    details.append(element("strong", "", order.name), element("p", "muted", `№ ${order.id} · ${date}`),
      element("p", "badge", `• ${tr(order.status)}${order.rub ? ` · ${order.rub} ₽` : ""}`));
    heading.append(icon("orders", true), details, element("strong", "", paymentAmount(order.usd, order.method)));
    card.append(heading);
    if (order.status === "awaiting_details") {
      card.append(element("p", "muted", tr(paymentLabels[order.method].waiting)));
    }
    if (order.receipt) {
      const actions = element("div", "order-actions");
      const {open, proof} = paymentLabels[order.method];
      actions.append(button(tr(open), () => botAction(`payment_${order.id}`), "secondary"),
        button(tr(proof), () => botAction(`receipt_${order.id}`), "secondary"));
      card.append(actions);
    }
    list.append(card);
  }
  if (!entries.length) {
    const empty = element("div", "page-card empty");
    empty.append(element("p", "muted", tr(shop.orders.length ? "emptyFilter" : "emptyOrders")));
    if (!shop.orders.length) empty.append(button(tr("toCatalog"), () => selectPage("catalog"), "secondary"));
    list.append(empty);
  }
  const newest = entries[0] || shop.orders[0];
  target.replaceChildren(controls, totals, list);
  if (newest) {
    const help = button(tr("orderHelp"), () => botAction(`support_${newest.id}`), "secondary order-help");
    help.prepend(icon("chat"));
    target.append(help);
  }
}

function renderProfile() {
  const target = field("profile");
  const user = shop.profile;
  const links = element("div", "profile-links");
  for (const [name, glyph, action] of [
    ["reviews", "spark", showReviews], ["faq", "shield", showFaq], ["support", "support", () => botAction("support")],
  ]) {
    const link = button(tr(name), action);
    link.prepend(icon(glyph));
    links.append(link);
  }
  if (!user) {
    target.replaceChildren(element("p", "notice", tr("openInBot")), links);
    return;
  }
  const identity = element("div", "identity");
  const name = element("div");
  name.append(element("strong", "", user.name || tr("profile")), element("small", "", `ID ${user.id}`));
  identity.append(element("span", "icon-tile avatar", user.name.slice(0, 1).toUpperCase() || "•"), name);
  const stats = statsCard([["bonus", usd(user.bonus)], ["friends", String(user.invited)]]);
  const referral = element("div", "page-card referral");
  const row = element("div", "referral-row");
  const input = element("input");
  input.value = user.referral_url;
  input.readOnly = true;
  input.setAttribute("aria-label", tr("referral"));
  const copy = button(tr("copy"), async () => {
    try {
      await navigator.clipboard.writeText(user.referral_url);
      copy.textContent = tr("copied");
    } catch {
      input.select();
    }
  }, "secondary");
  row.append(input, copy,
    button(tr("share"), () => openTelegram(`https://t.me/share/url?url=${encodeURIComponent(user.referral_url)}`), "secondary"));
  referral.append(element("h2", "", tr("invite")), element("p", "muted", `${user.ref_percent}% ${tr("refText")}`), row);
  target.replaceChildren(identity, stats, referral, links);
}

let refreshing = false;
async function refreshStorefront() {
  if (refreshing) return;
  if (document.visibilityState !== "visible" || !shop.profile || field("details").open) return;
  const orders = shop.orders;
  refreshing = true;
  try {
    const updated = await requestApi("storefront");
    if (shop.orders === orders && !field("details").open) {
      shop = updated;
      renderPage();
    }
  } catch {
    // Keep the last confirmed state while the connection is unavailable.
  } finally {
    refreshing = false;
  }
}
document.addEventListener("visibilitychange", refreshStorefront);
window.setInterval(() => {
  if (page === "orders" && shop.orders.some(order => order.status === "awaiting_details")) refreshStorefront();
}, 12000);
field("dialog-close").addEventListener("click", goBack);
field("details").addEventListener("cancel", event => {
  event.preventDefault();
  goBack();
});
field("details").addEventListener("close", () => {
  sheets.length = 0;
  telegram?.BackButton?.hide();
});
telegram?.BackButton?.onClick(goBack);
field("search-toggle").addEventListener("click", () => {
  if (!shop.items) return;
  searchOpen = !searchOpen;
  field("search-toggle").setAttribute("aria-expanded", String(searchOpen));
  field("search-field").hidden = !searchOpen;
  if (searchOpen) field("query").focus();
  else {
    field("query").value = "";
    renderProducts();
  }
});
field("query").addEventListener("input", renderProducts);
field("top-support").addEventListener("click", () => botAction("support"));
field("catalog-support").addEventListener("click", () => botAction("support"));

async function load() {
  try {
    shop = await requestApi("storefront");
    language = Number(shop.lang === "en");
    document.documentElement.lang = shop.lang;
    field("query").placeholder = tr("search");
    field("search-toggle").setAttribute("aria-label", tr("search"));
    field("top-support").setAttribute("aria-label", tr("support"));
    field("state").hidden = true;
    renderPage();
  } catch (error) {
    field("state").replaceChildren(element("span", "", tr(labels[error.message] ? error.message : "loadError") + " "),
      button(tr("retry"), load, "secondary"));
  } finally {
    telegram?.ready();
    telegram?.expand();
  }
}

if (telegram?.isVersionAtLeast?.("6.9")) telegram.setHeaderColor("#110f17");
if (telegram?.isVersionAtLeast?.("7.10")) telegram.setBottomBarColor("#110f17");
load();
