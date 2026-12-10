const apiRoot = document.body.dataset.apiRoot;
const siteRoot = document.body.dataset.siteRoot;
const staticSite = document.body.hasAttribute("data-static-site");
const pagesBackend = document.body.dataset.pagesBackend;
const reportsEnabled = !staticSite || Boolean(pagesBackend);
const canteenId = document.body.dataset.canteenId;
const themeButton = document.querySelector(".theme-button");
const priceFormat = new Intl.NumberFormat("ru-RU", { style: "currency", currency: "RUB" });
const dateFormat = new Intl.DateTimeFormat("ru-RU", { dateStyle: "long", timeZone: "Europe/Moscow" });
const relativeTime = new Intl.RelativeTimeFormat("ru-RU", { style: "short", numeric: "always" });
const plurals = new Intl.PluralRules("ru-RU");

const queueLabels = {
  low: "Небольшая очередь",
  medium: "Средняя очередь",
  high: "Большая очередь",
  unknown: "Нет свежих данных",
};

function node(tag, className = "", value = "") {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = value;
  return element;
}

function applyTheme() {
  const dark = localStorage.getItem("canteen-theme") !== "light";
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  themeButton.querySelector(".theme-label").textContent = dark ? "Светлая тема" : "Тёмная тема";
  themeButton.setAttribute("aria-label", dark ? "Включить светлую тему" : "Включить тёмную тему");
}

themeButton.addEventListener("click", () => {
  localStorage.setItem("canteen-theme", document.documentElement.dataset.theme === "dark" ? "light" : "dark");
  applyTheme();
});
applyTheme();

async function getJSON(path, options = {}) {
  const { headers, ...request } = options;
  const response = await fetch(path, {
    cache: "no-store",
    ...request,
    headers: { Accept: "application/json", ...headers },
  });
  if (!response.ok) {
    const error = new Error("Запрос завершился ошибкой");
    error.status = response.status;
    throw error;
  }
  return response.json();
}

async function getCanteenJSON(id, menu = false, fallback = true) {
  const suffix = id == null ? "" : `/${id}`;
  const endpoint = suffix + (menu ? "/menu?include_scheduled=1" : "");
  if (!staticSite) return getJSON(apiRoot + endpoint);
  if (pagesBackend) {
    try {
      return await getJSON(`${pagesBackend}/api/canteens${endpoint}`, { credentials: "omit" });
    } catch (error) {
      if (!fallback) throw error;
    }
  }
  const filename = id == null ? "/list.json" : menu ? `${suffix}/menu.json` : `${suffix}/detail.json`;
  return getJSON(apiRoot + filename);
}

function showMessage(container, text, retry) {
  const message = node("div", "message");
  const description = node("p", "", text);
  description.setAttribute("role", retry ? "alert" : "status");
  message.append(description);
  if (retry) {
    const button = node("button", "retry", "Повторить");
    button.type = "button";
    button.addEventListener("click", retry);
    message.append(button);
  }
  container.replaceChildren(message);
}

function openingStatus(canteen) {
  const status = node("span", "status");
  status.dataset.openingStatus = "";
  updateOpeningStatus(status, canteen);
  return status;
}

function updateOpeningStatus(status, canteen) {
  if (typeof canteen.is_open === "boolean") {
    status.dataset.state = canteen.is_open ? "open" : "closed";
    status.textContent = canteen.is_open ? "Открыто" : "Закрыто";
  } else {
    delete status.dataset.state;
    status.textContent = canteen.opening_hours ? "Часы по расписанию" : "Часы не указаны";
  }
}

function queueStatus(canteen) {
  if (!reportsEnabled) return "Статус очереди недоступен";
  if (canteen.occupancy_status === "unknown") {
    if (canteen.fresh_report_count === 1) return "Ждём ещё отметку";
    if (canteen.fresh_report_count > 1) return "Оценки расходятся";
  }
  return queueLabels[canteen.occupancy_status] ?? queueLabels.unknown;
}

function updateVoteCount(container, canteen) {
  const label = container.querySelector("[data-queue-votes]");
  const count = canteen.fresh_report_count;
  const forms = { one: "свежая отметка", few: "свежие отметки", many: "свежих отметок" };
  label.hidden = !count;
  label.textContent = count ? `${count} ${forms[plurals.select(count)]}` : "";
}

function voteCountLabel() {
  const label = node("span", "queue");
  label.dataset.queueVotes = "";
  return label;
}

function reportTime(canteen) {
  if (!canteen.last_report_at) return "";
  return new Intl.DateTimeFormat("ru-RU", {
    dateStyle: "short", timeStyle: "short", timeZone: "Europe/Moscow",
  }).format(new Date(canteen.last_report_at));
}

function reportAge(timestamp) {
  const minutes = Math.max(0, Math.floor((Date.now() - Date.parse(timestamp)) / 60_000));
  if (minutes === 0) return "только что";
  if (minutes < 60) return relativeTime.format(-minutes, "minute");
  if (minutes < 1440) return relativeTime.format(-Math.floor(minutes / 60), "hour");
  return relativeTime.format(-Math.floor(minutes / 1440), "day");
}

function updateQueueBadge(badge, canteen) {
  badge.textContent = queueStatus(canteen);
  badge.dataset.queueLevel = canteen.occupancy_status;
}

function updateQueueStatus(container, canteen) {
  updateQueueBadge(container.querySelector("[data-queue-status]"), canteen);
  updateVoteCount(container, canteen);
  updateOpeningStatus(container.querySelector("[data-opening-status]"), canteen);
  const time = container.querySelector("[data-report-time]");
  if (time) {
    const value = reportTime(canteen);
    time.textContent = value;
    time.parentElement.hidden = !value;
  }
}

function floorDescription(canteen) {
  const floor = `${canteen.floor} этаж`;
  return canteen.building ? `Корпус ${canteen.building} · ${floor}` : floor;
}

function renderLocation(canteen) {
  const card = node("li", "location");
  card.dataset.canteenId = canteen.id;
  const heading = node("div", "location-title");
  const link = node("a", "text-link", "Меню");
  link.href = `${siteRoot}canteens/${canteen.id}${staticSite ? "/" : ""}`;
  link.setAttribute("aria-label", `Меню: ${canteen.name}`);
  link.addEventListener("click", event => {
    if (!preview?.showModal || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    openPreview(canteen, link.href);
  });
  const actions = node("div", "location-actions");
  const summary = node("div", "queue-summary");
  const queue = node("span", "queue-badge");
  queue.dataset.queueStatus = "";
  summary.append(queue, voteCountLabel());
  actions.append(summary, link);
  heading.append(node("h3", "", canteen.name), openingStatus(canteen));
  card.append(
    heading,
    node("p", "location-meta", floorDescription(canteen)),
    actions,
  );
  updateQueueStatus(card, canteen);
  return card;
}

const floorInputs = [...document.querySelectorAll('input[name="map-floor"]')];
const openFilter = document.querySelector("#open-filter");
const preview = document.querySelector("#canteen-preview");
let locations = null;
let highlighted = [];
let previewCanteen = null;
let previewRequest = 0;
let queueRequest = 0;
const pendingReports = new Map();

function highlightLocations() {
  for (const card of document.querySelectorAll(".location")) {
    card.dataset.mapActive = String(highlighted.includes(card.dataset.canteenId));
  }
}

function visibleLocations() {
  const floor = floorInputs.find(input => input.checked).value;
  const openOnly = openFilter.getAttribute("aria-pressed") === "true";
  return locations.filter(canteen =>
    String(canteen.floor) === floor && (!openOnly || canteen.is_open === true));
}

function renderLocations() {
  const container = document.querySelector("#canteens");
  const floor = floorInputs.find(input => input.checked).value;
  const openOnly = openFilter.getAttribute("aria-pressed") === "true";
  const canteens = visibleLocations();
  const subtitle = document.querySelector("#list-floor");
  const counter = document.querySelector("#counter");
  subtitle.textContent = `${floor} этаж · Вернадского, 78`;
  counter.textContent = canteens.length;
  counter.hidden = false;
  if (!canteens.length) {
    showMessage(container, openOnly
      ? "Сейчас на этом этаже нет точек, отмеченных как открытые."
      : "На этом этаже в каталоге пока нет точек питания.");
    return;
  }
  const list = node("ul", "locations");
  list.append(...canteens.map(renderLocation));
  container.replaceChildren(list);
  highlightLocations();
}

async function loadLocations() {
  const container = document.querySelector("#canteens");
  container.setAttribute("aria-busy", "true");
  showMessage(container, "Загружаем список столовых…");
  try {
    locations = await getCanteenJSON();
    renderLocations();
    updateMapQueue();
  } catch {
    showMessage(container, "Не удалось загрузить список столовых.", loadLocations);
  } finally {
    container.setAttribute("aria-busy", "false");
  }
}

function updateMapQueue() {
  for (const canteen of locations) {
    const id = canteen.id;
    const pin = document.querySelector(`.map-pin[data-canteen-ids="${id}"]`);
    const key = document.querySelector(`[data-map-key="${id}"]`);
    const destination = document.getElementById(`map-place-${id}`);
    if (!pin || !key || !destination) continue;

    pin.dataset.queueLevel = key.dataset.queueLevel = canteen.occupancy_status;
    const label = pin.querySelector("span").textContent;
    pin.setAttribute("aria-label", `${label}, этаж ${canteen.floor}. ${queueStatus(canteen)}`);
    key.setAttribute("aria-label", `${label}. ${queueStatus(canteen)}`);
    updateQueueBadge(destination.querySelector("[data-queue-status]"), canteen);
    updateVoteCount(destination, canteen);
    const reportButton = destination.querySelector("[data-map-report]");
    if (reportButton) reportButton.disabled = false;
    const age = destination.querySelector("[data-report-age]");
    age.hidden = !canteen.last_report_at;
    if (canteen.last_report_at) {
      age.dateTime = canteen.last_report_at;
      age.textContent = reportAge(canteen.last_report_at);
      age.title = reportTime(canteen);
    }
  }
}

function updateCatalogQueue() {
  const cards = [...document.querySelectorAll(".location")];
  const shown = visibleLocations();
  if (cards.length !== shown.length || cards.some((card, index) => card.dataset.canteenId !== String(shown[index].id))) {
    renderLocations();
  } else {
    cards.forEach((card, index) => updateQueueStatus(card, shown[index]));
  }
  updateMapQueue();
  if (preview.open) {
    const point = locations.find(canteen => String(canteen.id) === previewCanteen);
    if (point) updateQueueStatus(document.querySelector("#preview-info"), point);
  }
}

async function refreshQueue(reportedId) {
  const request = ++queueRequest;
  const id = reportedId || canteenId;
  const latest = await getCanteenJSON(id, false, false);
  if (request !== queueRequest) return;
  if (canteenId) {
    updateQueueStatus(document.querySelector("#canteen-detail"), latest);
    return;
  }
  locations = id
    ? locations.map(canteen => canteen.id === latest.id ? latest : canteen)
    : latest;
  updateCatalogQueue();
}

async function sendReport(form, payload) {
  const request = {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  };
  if (!staticSite) {
    request.headers["X-CSRFToken"] = form.elements.csrfmiddlewaretoken.value;
    return getJSON(form.action, request);
  }

  const key = `canteen-pages-voter:${pagesBackend}`;
  async function getToken() {
    const existing = localStorage.getItem(key);
    if (existing) return existing;
    const { token } = await getJSON(`${pagesBackend}/api/public/session`, { credentials: "omit" });
    const saved = localStorage.getItem(key) || token;
    localStorage.setItem(key, saved);
    return saved;
  }
  request.credentials = "omit";
  request.headers.Authorization = `Bearer ${await getToken()}`;
  try {
    return await getJSON(form.action, request);
  } catch (error) {
    if (error.status !== 401) throw error;
    localStorage.removeItem(key);
    request.headers.Authorization = `Bearer ${await getToken()}`;
    return getJSON(form.action, request);
  }
}

function queueReportForm(id) {
  const form = document.querySelector("#queue-report-template").content.firstElementChild.cloneNode(true);
  form.action = staticSite ? `${pagesBackend}/api/public/canteens/${id}/reports` : `${apiRoot}/${id}/reports`;
  const fieldset = form.querySelector("fieldset");
  const feedback = form.querySelector(".queue-feedback");
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const level = event.submitter?.value;
    if (!level || fieldset.disabled) return;

    const key = `${id}:${level}`;
    const submissionId = pendingReports.get(key) || crypto.randomUUID();
    pendingReports.set(key, submissionId);
    fieldset.disabled = true;
    feedback.textContent = "Отправляем отметку…";
    try {
      await sendReport(form, { level, submission_id: submissionId });
      pendingReports.delete(key);
      feedback.textContent = "Отметка сохранена.";
      try {
        await refreshQueue(id);
      } catch {
        feedback.textContent = "Отметка сохранена. Статус обновится при следующей проверке.";
      }
    } catch (error) {
      if (error.status >= 400 && error.status < 500) pendingReports.delete(key);
      feedback.textContent = "Не удалось отправить отметку. Нажмите на тот же уровень ещё раз.";
    } finally {
      fieldset.disabled = false;
    }
  });
  return form;
}

function renderCanteen(canteen) {
  const container = document.querySelector("#canteen-detail");
  const details = node("dl");
  const fields = [
    ["Расположение", floorDescription(canteen)],
    ["Как найти", canteen.landmark],
    ["Часы работы", canteen.opening_hours],
  ];
  for (const [label, value] of fields) {
    if (!value) continue;
    const field = node("div");
    field.append(node("dt", "", label), node("dd", "", value));
    details.append(field);
  }
  const queue = node("span");
  queue.dataset.queueStatus = "";
  const queueRow = node("div");
  const queueDetails = node("dd", "queue-summary");
  queueDetails.append(queue, voteCountLabel());
  queueRow.append(node("dt", "", "Очередь"), queueDetails);
  const time = node("dd");
  time.dataset.reportTime = "";
  const timeRow = node("div");
  timeRow.append(node("dt", "", "Последняя отметка"), time);
  details.append(queueRow, timeRow);
  const card = node("div", "detail-card");
  card.append(details);
  if (reportsEnabled) card.append(queueReportForm(canteen.id));
  container.replaceChildren(node("h1", "", canteen.name), openingStatus(canteen), card);
  updateQueueStatus(container, canteen);
  document.title = `${canteen.name} · Столовые РТУ МИРЭА`;
  const backLink = document.querySelector(".back-link");
  const backUrl = new URL(backLink.href);
  backUrl.searchParams.set("floor", canteen.floor);
  backLink.href = backUrl;
}

function renderDish(dish) {
  const row = node("li", "dish");
  const heading = node("div", "dish-top");
  heading.append(node("strong", "", dish.name), node("span", "price", priceFormat.format(dish.price)));
  const caloriesUnit = { per_100g: "на 100 г", per_portion: "на порцию" }[dish.calories_unit];
  const info = [
    dish.portion_grams != null && `${dish.portion_grams} г`,
    dish.portion_ml != null && `${dish.portion_ml} мл`,
    dish.calories != null && caloriesUnit && `${dish.calories} ккал ${caloriesUnit}`,
    dish.available_from && dish.available_until && `${dish.available_from}–${dish.available_until}`,
  ].filter(Boolean);
  row.append(heading);
  if (info.length) row.append(node("p", "dish-meta", info.join(" · ")));
  if (dish.description) row.append(node("p", "dish-description", dish.description));
  return row;
}

function renderMenu(container, menu) {
  if (!menu.dishes.length) {
    showMessage(container, menu.id == null ? "Меню пока не добавлено." : "Сейчас в меню нет доступных блюд.");
    return;
  }
  const categories = new Map();
  for (const dish of menu.dishes) {
    if (!categories.has(dish.category)) categories.set(dish.category, []);
    categories.get(dish.category).push(dish);
  }
  const groups = document.createDocumentFragment();
  for (const [category, dishes] of categories) {
    const list = node("ul", "dishes");
    list.append(...dishes.map(renderDish));
    groups.append(node(container.id === "menu" ? "h3" : "h4", "menu-category", category), list);
  }
  container.replaceChildren(groups);
}

function menuDateLabel(menu) {
  return menu.valid_on ? `Меню от ${dateFormat.format(new Date(menu.valid_on))}` : "";
}

async function loadPreviewMenu(id) {
  const request = ++previewRequest;
  const container = document.querySelector("#preview-menu-content");
  const date = document.querySelector("#preview-menu-date");
  date.textContent = "";
  container.setAttribute("aria-busy", "true");
  showMessage(container, "Загружаем меню…");
  try {
    const menu = await getCanteenJSON(id, true);
    if (request === previewRequest) {
      date.textContent = menuDateLabel(menu);
      renderMenu(container, menu);
    }
  } catch {
    if (request === previewRequest) {
      showMessage(container, "Не удалось загрузить меню.", () => loadPreviewMenu(id));
    }
  } finally {
    if (request === previewRequest) container.setAttribute("aria-busy", "false");
  }
}

function openPreview(canteen, href) {
  previewCanteen = String(canteen.id);
  document.querySelector("#preview-title").textContent = canteen.name;
  document.querySelector("#preview-floor").textContent = floorDescription(canteen);
  const info = document.querySelector("#preview-info");
  const queue = node("span", "queue-badge");
  queue.dataset.queueStatus = "";
  const summary = node("div", "queue-summary");
  summary.append(queue, voteCountLabel());
  const time = node("span", "queue");
  time.dataset.reportTime = "";
  const timeRow = node("p", "queue");
  timeRow.append("Последняя отметка · ", time);
  info.replaceChildren(
    openingStatus(canteen),
    node("p", "", canteen.landmark),
    summary,
    timeRow,
  );
  updateQueueStatus(info, canteen);
  if (reportsEnabled) {
    document.querySelector("#preview-report").replaceChildren(queueReportForm(canteen.id));
  }
  document.querySelector("#preview-detail").href = href;
  const locatable = [...document.querySelectorAll(".map-pin[data-canteen-ids]")]
    .some(pin => pin.dataset.canteenIds.split(" ").includes(previewCanteen));
  document.querySelector("#preview-locate").hidden = !locatable;
  preview.showModal();
  loadPreviewMenu(canteen.id);
}

async function loadMenu() {
  const container = document.querySelector("#menu");
  container.setAttribute("aria-busy", "true");
  showMessage(container, "Загружаем меню…");
  try {
    const menu = await getCanteenJSON(canteenId, true);
    document.querySelector("#menu-date").textContent = menuDateLabel(menu);
    renderMenu(container, menu);
  } catch {
    showMessage(container, "Не удалось загрузить меню.", loadMenu);
  } finally {
    container.setAttribute("aria-busy", "false");
  }
}

async function loadCanteen() {
  const container = document.querySelector("#canteen-detail");
  container.setAttribute("aria-busy", "true");
  try {
    renderCanteen(await getCanteenJSON(canteenId));
    document.querySelector("#menu-section").hidden = false;
    await loadMenu();
  } catch (error) {
    if (error.status === 404) {
      showMessage(container, "Столовая не найдена.");
    } else {
      showMessage(container, "Не удалось загрузить карточку столовой.", loadCanteen);
    }
    container.prepend(node("h1", "", "Столовая"));
  } finally {
    container.setAttribute("aria-busy", "false");
  }
}

if (canteenId) {
  loadCanteen();
} else {
  for (const button of document.querySelectorAll("[data-map-report]")) {
    button.addEventListener("click", () => {
      const container = document.getElementById(button.getAttribute("aria-controls"));
      container.hidden = !container.hidden;
      button.setAttribute("aria-expanded", String(!container.hidden));
      if (!container.hidden && !container.firstElementChild) {
        container.append(queueReportForm(button.dataset.mapReport));
      }
      if (!container.hidden) container.querySelector("button").focus();
    });
  }
  openFilter.addEventListener("click", () => {
    const active = openFilter.getAttribute("aria-pressed") === "true";
    openFilter.setAttribute("aria-pressed", String(!active));
    if (locations) renderLocations();
  });
  document.addEventListener("canteen:map-selection", event => {
    highlighted = event.detail;
    highlightLocations();
  });
  document.querySelector("#preview-locate").addEventListener("click", () => {
    preview.close();
    document.dispatchEvent(new CustomEvent("canteen:locate", { detail: previewCanteen }));
  });
  preview.addEventListener("close", () => {
    if (!preview.open) previewRequest++;
  });
  const url = new URL(location.href);
  const requestedFloor = floorInputs.find(input => input.value === url.searchParams.get("floor"));
  if (requestedFloor) requestedFloor.checked = true;
  for (const input of floorInputs) {
    input.addEventListener("change", () => {
      url.searchParams.set("floor", input.value);
      history.replaceState(null, "", url);
      if (locations) renderLocations();
    });
  }
  loadLocations();
}

if (reportsEnabled) window.setInterval(() => {
  if (locations || document.querySelector("#canteen-detail [data-queue-status]")) {
    refreshQueue().catch(() => {});
  }
}, 60_000);
