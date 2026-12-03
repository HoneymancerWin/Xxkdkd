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
  helpText: ["Менеджер поможет подобрать услугу", "Ask the manager which service fits"],
  payment: ["Оплата", "Payment"], bank: ["QR или реквизиты", "QR or bank transfer"],
  delivery: ["Выдача", "Delivery"], inChat: ["В чате", "In chat"],
  guarantee: ["Гарантия", "Guarantee"], independent: ["Независимый сервис, не связан с Anthropic и OpenAI.",
    "Independent service, unaffiliated with Anthropic and OpenAI."],
  reviews: ["Отзывы клиентов", "Customer reviews"], faq: ["Вопросы и ответы", "Questions and answers"],
  buy: ["Перейти к оплате в боте", "Continue to payment in the bot"],
  unavailable: ["Оплата пока недоступна. Напишите менеджеру.", "Payment is unavailable. Contact the manager."],
  openInBot: ["Откройте магазин через кнопку «Магазин» в Telegram.", "Open the shop using the bot menu in Telegram."],
  loadError: ["Не удалось загрузить магазин.", "The shop could not load."], retry: ["Повторить", "Retry"],
  nothing: ["Ничего не найдено.", "No results."], emptyOrders: ["У вас пока нет заказов.", "You have no orders yet."],
  toCatalog: ["В каталог", "Browse catalog"], receipt: ["Отправить чек", "Send receipt"],
  pending: ["Ожидает оплаты", "Awaiting payment"], review: ["Проверка оплаты", "Under review"],
  paid: ["Оплачен", "Paid"], done: ["Выполнен", "Completed"], cancelled: ["Отменён", "Cancelled"],
  bonus: ["Бонусный баланс", "Bonus balance"], friends: ["Друзей по ссылке", "Friends invited"],
  invite: ["Пригласи друга", "Invite a friend"], refText: ["от оплаты друга начисляется бонусами.",
    "of your friend's payment is added to your bonus balance."],
  referral: ["Реферальная ссылка", "Referral link"], copy: ["Копировать", "Copy"],
  copied: ["Скопировано", "Copied"], share: ["Поделиться", "Share"],
  close: ["Закрыть", "Close"], noInfo: ["Информация появится здесь.", "Information will appear here."],
};
let shop = {};
let language = 0;
let page = "catalog";
let service = "claude";
let category = "all";
let searchOpen = false;

const tr = key => labels[key]?.[language] ?? key;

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

function botLink(action) {
  return shop.bot ? `https://t.me/${shop.bot}?start=${encodeURIComponent(action)}` : "";
}

function openTelegram(url) {
  if (telegram?.initData && telegram.openTelegramLink) {
    telegram.openTelegramLink(url);
  } else {
    window.location.href = url;
  }
}

function showDialog(title, body) {
  field("dialog-title").textContent = title;
  field("dialog-body").replaceChildren(...body);
  if (!field("details").open) field("details").showModal();
}

function support() {
  const url = botLink("support");
  if (url) openTelegram(url);
  else showDialog(tr("support"), [element("p", "muted", tr("openInBot"))]);
}

function selectPage(next) {
  page = next;
  renderPage();
  window.scrollTo(0, 0);
}

function renderPage() {
  const catalog = page === "catalog";
  const title = field("page-title");
  title.replaceChildren();
  if (catalog) title.append(element("span", "status-dot"));
  title.append(tr(page));
  for (const section of pages) field(section).hidden = page !== section;
  field("search-toggle").style.visibility = catalog ? "visible" : "hidden";
  field("search-field").hidden = !catalog || !searchOpen;

  const icons = {catalog: "▦", orders: "▤", profile: "♙"};
  field("navigation").replaceChildren(...pages.map(name => {
    const item = button("", () => selectPage(name));
    const icon = element("span", "nav-icon", icons[name]);
    icon.setAttribute("aria-hidden", "true");
    item.append(icon, element("span", "", tr(name)));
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
    document.getElementById(name)?.focus({preventScroll: true});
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
  const blocks = [["▰", tr("payment"), tr("bank")], ["▱", tr("delivery"), tr("inChat")],
    ["◇", tr("guarantee"), tr("support")]];
  field("shop-meta").replaceChildren(...blocks.map(([icon, title, caption]) => {
    const item = element("div");
    const symbol = element("span", "", icon);
    symbol.setAttribute("aria-hidden", "true");
    item.append(symbol, element("strong", "", title), element("small", "", caption));
    return item;
  }));
  field("catalog-support").replaceChildren(element("strong", "", tr("help")), element("small", "", tr("helpText")));
  field("independent").textContent = tr("independent");
  renderProducts();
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
    const row = button("", () => showProduct(item), "product");
    const icon = element("span", `product-icon ${item.service}`, item.category === "accounts" ? "▣" : "✦");
    icon.setAttribute("aria-hidden", "true");
    const text = element("span", "item-text");
    text.append(element("strong", "", item.name), element("small", "", item.description || tr(item.category)));
    const prices = element("span", "prices");
    prices.append(element("strong", "", usd(item.usd)), element("small", "", `≈ ${item.rub} ₽`));
    row.append(icon, text, prices);
    return row;
  }));
}

function usd(value) {
  return new Intl.NumberFormat("en-US", {style: "currency", currency: "USD"}).format(value);
}

function showProduct(item) {
  const body = [element("p", "", `${usd(item.usd)}  ·  ≈ ${item.rub} ₽`)];
  if (item.description) body.push(element("p", "muted", item.description));
  const url = botLink(`item_${item.id}`);
  const actions = element("div", "actions");
  if (url && shop.payment_methods.length) {
    actions.append(button(tr("buy"), () => openTelegram(url), "primary"));
  } else {
    body.push(element("p", "muted", tr(url ? "unavailable" : "openInBot")));
  }
  actions.append(button(tr("support"), support, "secondary"));
  body.push(actions);
  showDialog(item.name, body);
}

function renderOrders() {
  const target = field("orders");
  if (!shop.profile || !shop.orders.length) {
    const card = element("div", "page-card");
    card.append(element("p", "", tr(shop.profile ? "emptyOrders" : "openInBot")),
      button(tr("toCatalog"), () => selectPage("catalog"), "secondary"));
    target.replaceChildren(card);
    return;
  }
  const list = element("div", "orders-list");
  for (const order of shop.orders) {
    const card = element("article", "order");
    const heading = element("header");
    heading.append(element("strong", "", `#${order.id} · ${order.name}`), element("strong", "", order.amount));
    const date = new Intl.DateTimeFormat(language ? "en" : "ru").format(new Date(order.created_at * 1000));
    card.append(heading, element("p", "muted", `${tr(order.status)} · ${date}`));
    if (order.receipt) card.append(button(tr("receipt"), () => openTelegram(botLink(`receipt_${order.id}`)), "secondary"));
    list.append(card);
  }
  target.replaceChildren(list);
}

function renderProfile() {
  const target = field("profile");
  const user = shop.profile;
  if (!user) {
    target.replaceChildren(element("p", "notice", tr("openInBot")));
    return;
  }
  const identity = element("div", "identity");
  const name = element("div");
  name.append(element("strong", "", user.name || tr("profile")), element("small", "", `ID ${user.id}`));
  identity.append(element("span", "avatar", user.name.slice(0, 1).toUpperCase() || "•"), name);
  const stats = element("div", "stats");
  for (const [label, value] of [["bonus", usd(user.bonus)], ["friends", String(user.invited)]]) {
    const card = element("div", "page-card");
    card.append(element("small", "", tr(label)), element("strong", "", value));
    stats.append(card);
  }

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

  const links = element("div", "profile-links");
  links.append(button(tr("reviews"), () => showDialog(tr("reviews"), [element("p", "", shop.info.reviews || tr("noInfo"))])),
    button(tr("faq"), () => {
      const entries = (shop.info.faq || []).map(entry => {
        const node = element("details");
        node.append(element("summary", "", entry.title), element("p", "muted", entry.text));
        return node;
      });
      showDialog(tr("faq"), entries.length ? entries : [element("p", "muted", tr("noInfo"))]);
    }),
    button(tr("support"), support));
  target.replaceChildren(identity, stats, referral, links);
}

field("search-toggle").addEventListener("click", () => {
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
field("top-support").addEventListener("click", support);
field("catalog-support").addEventListener("click", support);

async function load() {
  const headers = telegram?.initData ? {"X-Telegram-Init-Data": telegram.initData} : {};
  try {
    const response = await fetch("./api/storefront", {headers, cache: "no-store"});
    if (response.status === 401) throw new Error(tr("openInBot"));
    if (!response.ok) throw new Error(tr("loadError"));
    shop = await response.json();
    language = Number(shop.lang === "en");
    document.documentElement.lang = shop.lang;
    field("query").placeholder = tr("search");
    field("search-toggle").setAttribute("aria-label", tr("search"));
    field("top-support").setAttribute("aria-label", tr("support"));
    field("dialog-close").setAttribute("aria-label", tr("close"));
    field("state").hidden = true;
    renderPage();
  } catch (error) {
    field("state").replaceChildren(element("span", "", error.message + " "), button(tr("retry"), load, "secondary"));
  } finally {
    telegram?.ready();
    telegram?.expand();
  }
}

load();
