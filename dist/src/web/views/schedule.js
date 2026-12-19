// Расписание: карточки залов и занятия с фильтрами по залу и дню недели.

import { fetchGyms, fetchSchedule, publicUrl } from "../db.js";

const DAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];
const ui = { gyms: [], rows: [], gym: 0, day: 0 };

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) {
    node.className = className;
  }
  if (text !== undefined) {
    node.textContent = text;
  }
  return node;
}

function gymCard(gym) {
  const box = el("article", "card");
  box.dataset.editTable = "gyms";
  box.dataset.editId = String(gym.id);
  box.dataset.dragId = String(gym.id);
  if (gym.photo_url) {
    const img = document.createElement("img");
    img.className = "gym__photo";
    img.src = publicUrl(gym.photo_url);
    img.alt = gym.name || "Зал клуба";
    img.loading = "lazy";
    box.append(img);
  }
  box.append(el("h3", "panel__title", gym.name || "Зал"));
  box.append(el("p", "muted", gym.address || "Адрес уточняется"));
  if (gym.description) {
    box.append(el("p", "muted", gym.description));
  }
  return box;
}

function chip(label, active, onPick) {
  const button = el("button", active ? "chip chip--active" : "chip", label);
  button.type = "button";
  button.addEventListener("click", onPick);
  return button;
}

function pickGym(id) {
  ui.gym = id;
  redraw();
}

function pickDay(value) {
  ui.day = value;
  redraw();
}

function filtersNode() {
  const box = el("div", "filters");
  box.append(chip("Все залы", ui.gym === 0, () => pickGym(0)));
  ui.gyms.forEach((gym) => {
    const id = Number(gym.id);
    box.append(chip(gym.name || "Зал", ui.gym === id, () => pickGym(id)));
  });
  box.append(chip("Все дни", ui.day === 0, () => pickDay(0)));
  DAYS.forEach((name, index) => {
    const value = index + 1;
    box.append(chip(name, ui.day === value, () => pickDay(value)));
  });
  return box;
}

function matches(row) {
  const gymOk = ui.gym === 0 || Number(row.gym_id) === ui.gym;
  const dayOk = ui.day === 0 || Number(row.day_of_week) === ui.day;
  return gymOk && dayOk;
}

function cell(text) {
  const node = document.createElement("td");
  node.textContent = text || "";
  return node;
}

function byTime(left, right) {
  const day = Number(left.day_of_week) - Number(right.day_of_week);
  if (day !== 0) {
    return day;
  }
  return String(left.time_range || "").localeCompare(String(right.time_range || ""));
}

function headRow() {
  const row = document.createElement("tr");
  ["День и время", "Группа", "Тренер"].forEach((text) => {
    const th = document.createElement("th");
    th.scope = "col";
    th.textContent = text;
    row.append(th);
  });
  return row;
}

function bodyRows() {
  const body = document.createElement("tbody");
  body.dataset.dragGroup = "schedule";
  const rows = ui.rows.filter(matches).sort(byTime);
  if (!rows.length) {
    const tr = document.createElement("tr");
    const td = cell("Занятий по этому фильтру нет.");
    td.colSpan = 3;
    tr.append(td);
    body.append(tr);
    return body;
  }
  rows.forEach((row) => {
    const tr = document.createElement("tr");
    tr.dataset.editTable = "schedule";
    tr.dataset.editId = String(row.id);
    tr.dataset.dragId = String(row.id);
    const day = DAYS[Number(row.day_of_week) - 1] || "—";
    tr.append(cell(`${day}, ${row.time_range || ""}`.trim()));
    tr.append(cell(row.group_name));
    tr.append(cell(row.trainer_name));
    body.append(tr);
  });
  return body;
}

function tableNode() {
  const wrap = el("div", "table-wrap");
  const table = el("table", "schedule");
  const head = document.createElement("thead");
  head.append(headRow());
  table.append(head, bodyRows());
  wrap.append(table);
  return wrap;
}

function redraw() {
  const host = document.getElementById("schedule-body");
  if (!host) {
    return;
  }
  host.textContent = "";
  host.append(filtersNode());
  host.append(tableNode());
}

async function loadSchedule(state) {
  const [rows, gyms] = await Promise.all([fetchSchedule(), fetchGyms()]);
  ui.rows = rows;
  ui.gyms = gyms;
  state.schedule = rows;
}

function sidebarCard() {
  const card = el("section", "panel");
  card.append(el("h2", "panel__title", "Как выбрать зал"));
  card.append(el("p", "muted", "Фильтры показывают занятия только выбранного зала и дня."));
  return card;
}

export async function render({ view, sidebar, state }) {
  view.append(el("h1", "page-title", "Расписание"));
  view.append(el("p", "page-lead", "Выберите зал и день недели."));
  try {
    await loadSchedule(state);
  } catch (error) {
    view.append(el("p", "muted", "Не удалось загрузить расписание."));
    console.warn("Магма: расписание", error);
    return;
  }
  if (ui.gyms.length) {
    const gyms = el("div", "gyms");
    gyms.dataset.dragGroup = "gyms";
    ui.gyms.forEach((gym) => gyms.append(gymCard(gym)));
    view.append(el("h2", "panel__title", "Залы клуба"));
    view.append(gyms);
  }
  const body = el("div", "content");
  body.id = "schedule-body";
  view.append(body);
  redraw();
  if (sidebar) {
    sidebar.append(sidebarCard());
  }
}
