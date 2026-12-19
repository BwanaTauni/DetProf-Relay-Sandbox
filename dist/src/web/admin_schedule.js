// Панель «Расписание»: занятия по залам, дням, времени и тренерам.

import {
  fetchGyms,
  fetchSchedule,
  updateRow,
  insertRow,
  removeRow,
} from "./db.js";
import { status, input, select, label, action, block } from "./admin_form.js";

const DAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];
const ALL = "all";

const view = { rows: [], gyms: [], gym: ALL };

function dayOptions() {
  return DAYS.map((name, index) => [index + 1, name]);
}

function gymOptions() {
  return view.gyms.map((gym) => [gym.id, gym.name || "Зал"]);
}

function matches(row) {
  return view.gym === ALL || String(row.gym_id) === String(view.gym);
}

async function saveRow(row, form, note, refresh) {
  try {
    await updateRow("schedule", row.id, {
      gym_id: Number(form.gym_id.value),
      day_of_week: Number(form.day_of_week.value),
      time_range: form.time_range.value.trim(),
      group_name: form.group_name.value.trim(),
      trainer_name: form.trainer_name.value.trim(),
    });
    note.textContent = "Занятие сохранено.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

async function dropRow(row, note, refresh) {
  try {
    await removeRow("schedule", row.id);
    note.textContent = "Занятие удалено.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

function fields(row) {
  return {
    gym_id: select("gym_id", gymOptions(), row.gym_id),
    day_of_week: select("day_of_week", dayOptions(), row.day_of_week),
    time_range: input("time_range", row.time_range),
    group_name: input("group_name", row.group_name),
    trainer_name: input("trainer_name", row.trainer_name),
  };
}

function rowBlock(row, note, refresh) {
  const form = fields(row);
  return block([
    label("Зал", form.gym_id),
    label("День", form.day_of_week),
    label("Время", form.time_range),
    label("Группа", form.group_name),
    label("Тренер", form.trainer_name),
    action("Сохранить", () => saveRow(row, form, note, refresh)),
    action("Удалить", () => dropRow(row, note, refresh), "btn btn--ghost"),
  ]);
}

async function addRow(form, note, refresh) {
  try {
    await insertRow("schedule", {
      gym_id: Number(form.gym_id.value),
      day_of_week: Number(form.day_of_week.value),
      time_range: form.time_range.value.trim(),
      group_name: form.group_name.value.trim() || "Новая группа",
      trainer_name: form.trainer_name.value.trim(),
    });
    note.textContent = "Занятие добавлено.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

function addForm(note, refresh) {
  const form = document.createElement("form");
  form.className = "admin__form";
  form.append(label("Зал", select("gym_id", gymOptions(), view.gym)));
  form.append(label("День", select("day_of_week", dayOptions(), 1)));
  form.append(label("Время", input("time_range", "18:00–19:00")));
  form.append(label("Группа", input("group_name", "")));
  form.append(label("Тренер", input("trainer_name", "")));
  const add = document.createElement("button");
  add.type = "submit";
  add.className = "btn";
  add.textContent = "Добавить занятие";
  form.append(add);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    addRow(form, note, refresh);
  });
  return form;
}

function filterChips() {
  const box = document.createElement("div");
  box.className = "chips";
  const options = [[ALL, "Все залы"]].concat(gymOptions());
  options.forEach(([value, caption]) => {
    const active = String(view.gym) === String(value) ? "chip chip--active" : "chip";
    box.append(action(caption, () => {
      view.gym = value;
      renderList();
    }, active));
  });
  return box;
}

function renderList() {
  const body = document.getElementById("admin-schedule-list");
  if (!body) {
    return;
  }
  body.textContent = "";
  const note = status("", false);
  const refresh = () => renderScheduleAdmin({}, body);
  const rows = view.rows.filter(matches);
  if (!rows.length) {
    body.append(status("Занятий нет. Добавьте первое ниже.", false));
    return;
  }
  rows.forEach((row) => body.append(rowBlock(row, note, refresh)));
  body.append(note);
}

export async function renderScheduleAdmin(state, body) {
  body.textContent = "";
  const list = document.createElement("div");
  list.id = "admin-schedule-list";
  try {
    const [rows, gyms] = await Promise.all([fetchSchedule(), fetchGyms()]);
    view.rows = rows;
    view.gyms = gyms;
    state.schedule = rows;
  } catch (error) {
    body.append(status(`Расписание не загрузилось: ${error.message}`, true));
    return;
  }
  body.append(filterChips());
  body.append(list);
  body.append(addForm(status("", false), () => renderScheduleAdmin(state, body)));
  renderList();
}
