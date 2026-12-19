// Расписание: фильтры по залам и дням недели, таблица занятий.

import { fetchGyms, fetchSchedule } from "./db.js";

const DAYS = [
  "Понедельник", "Вторник", "Среда", "Четверг",
  "Пятница", "Суббота", "Воскресенье",
];

const view = { rows: [], gyms: [], gym: 0, day: 0 };

function dayName(value) {
  return DAYS[Number(value) - 1] || "День не указан";
}

function chip(label, active, onPick) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = active ? "chip chip--active" : "chip";
  button.textContent = label;
  button.addEventListener("click", onPick);
  return button;
}

function pickGym(id) {
  view.gym = id;
  renderFilters();
  renderRows();
}

function pickDay(value) {
  view.day = value;
  renderFilters();
  renderRows();
}

function renderFilters() {
  const box = document.getElementById("schedule-filters");
  if (!box) {
    return;
  }
  box.textContent = "";
  box.append(chip("Все залы", view.gym === 0, () => pickGym(0)));
  view.gyms.forEach((gym) => {
    const id = Number(gym.id);
    box.append(chip(gym.name || "Зал", view.gym === id, () => pickGym(id)));
  });
  box.append(chip("Все дни", view.day === 0, () => pickDay(0)));
  DAYS.forEach((name, index) => {
    const value = index + 1;
    box.append(chip(name, view.day === value, () => pickDay(value)));
  });
}

function matches(row) {
  const gymOk = view.gym === 0 || Number(row.gym_id) === view.gym;
  const dayOk = view.day === 0 || Number(row.day_of_week) === view.day;
  return gymOk && dayOk;
}

function cell(text) {
  const node = document.createElement("td");
  node.textContent = text || "";
  return node;
}

function emptyRow(message) {
  const row = document.createElement("tr");
  const node = cell(message);
  node.colSpan = 3;
  row.append(node);
  return row;
}

function byTime(left, right) {
  const day = Number(left.day_of_week) - Number(right.day_of_week);
  if (day !== 0) {
    return day;
  }
  return String(left.time_range || "").localeCompare(String(right.time_range || ""));
}

function renderRows() {
  const body = document.getElementById("schedule-list");
  if (!body) {
    return;
  }
  body.textContent = "";
  const rows = view.rows.filter(matches).sort(byTime);
  if (!rows.length) {
    body.append(emptyRow("Занятий по этому фильтру нет."));
    return;
  }
  rows.forEach((row) => {
    const line = document.createElement("tr");
    const time = `${dayName(row.day_of_week)}, ${row.time_range || ""}`;
    line.append(cell(time.trim()));
    line.append(cell(row.group_name));
    line.append(cell(row.trainer_name));
    body.append(line);
  });
}

export async function renderSchedule(state) {
  const body = document.getElementById("schedule-list");
  if (!body) {
    return;
  }
  try {
    const [rows, gyms] = await Promise.all([fetchSchedule(), fetchGyms()]);
    view.rows = rows;
    view.gyms = gyms;
    state.schedule = rows;
  } catch (error) {
    body.textContent = "";
    body.append(emptyRow("Не удалось загрузить расписание."));
    console.warn("Магма: расписание", error);
    return;
  }
  renderFilters();
  renderRows();
}
