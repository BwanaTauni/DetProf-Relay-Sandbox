/* ui.js — DOM-набор: элементы, модалки, тосты, пустые состояния, скелетон */
let modalSeq = 0;
let lockCount = 0;
const modalStack = [];
const FOCUSABLE = 'a[href], button:not([disabled]), input, select, textarea, [tabindex]:not([tabindex="-1"])';

export function el(tag, attrs, ...kids) {
  const node = document.createElement(tag);
  const a = attrs || {};
  if (a.class) node.className = a.class;
  if (a.id) node.id = a.id;
  if (a.text != null) node.textContent = String(a.text);
  if (a.html != null) node.innerHTML = String(a.html);
  if (a.attrs) {
    for (const [key, val] of Object.entries(a.attrs)) {
      if (val != null) node.setAttribute(key, String(val));
    }
  }
  if (a.on) {
    for (const [key, val] of Object.entries(a.on)) node.addEventListener(key, val);
  }
  for (const kid of kids.flat(4)) {
    if (kid == null || kid === false) continue;
    node.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return node;
}

export function frag(...kids) {
  const box = document.createDocumentFragment();
  for (const kid of kids.flat(4)) {
    if (kid == null || kid === false) continue;
    box.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return box;
}

export function swap(container, node) {
  container.replaceChildren(node);
}

export function chip(text, kind) {
  return el("span", { class: "chip" + (kind ? " chip--" + kind : ""), text });
}

export function demoChip() {
  return el("span", { class: "chip text-xs", text: "демо-данные" });
}

export function btn(label, kind, onClick) {
  const cls = "btn" + (kind ? " btn--" + kind : "");
  return el("button", { class: cls, text: label, on: { click: onClick } });
}

export function field(label, input) {
  return el("label", { class: "field" }, el("span", { text: label }), input);
}

function lockScroll() {
  lockCount += 1;
  if (lockCount === 1) document.body.style.overflow = "hidden";
}

function unlockScroll() {
  lockCount = Math.max(0, lockCount - 1);
  if (lockCount === 0) document.body.style.overflow = "";
}

function tabCycle(panel) {
  return (event) => {
    if (event.key !== "Tab") return;
    const items = [...panel.querySelectorAll(FOCUSABLE)].filter((node) => node.offsetParent !== null);
    if (!items.length) return;
    const first = items[0];
    const last = items[items.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  };
}

export function openModal(opts) {
  const root = document.getElementById("modal-root");
  const opener = document.activeElement;
  const titleId = "modal-title-" + (modalSeq += 1);
  const closeBtn = el("button", { class: "icon-btn", text: "✕", attrs: { "aria-label": "Закрыть" } });
  const body = el("div", { class: "modal__body" }, opts.content);
  const head = el("div", { class: "modal__head" }, el("h2", { class: "modal__title", id: titleId, text: opts.title || "" }), closeBtn);
  const panel = el("div", { class: "modal__panel" }, head, body);
  const backdrop = el("div", { class: "modal__backdrop" });
  const wrap = el("div", {
    class: "modal",
    attrs: { role: "dialog", "aria-modal": "true", "aria-labelledby": titleId },
  }, backdrop, panel);
  let closed = false;
  const close = () => {
    if (closed) return;
    closed = true;
    wrap.remove();
    const idx = modalStack.indexOf(handle);
    if (idx >= 0) modalStack.splice(idx, 1);
    unlockScroll();
    if (opener && opener.focus) opener.focus();
    if (opts.onClose) opts.onClose();
  };
  const handle = { close, wrap, panel, body };
  closeBtn.addEventListener("click", close);
  backdrop.addEventListener("click", close);
  wrap.addEventListener("keydown", (event) => {
    if (event.key === "Escape") { event.stopPropagation(); close(); return; }
    tabCycle(panel)(event);
  });
  root.append(wrap);
  modalStack.push(handle);
  lockScroll();
  const firstField = panel.querySelector("input, textarea, select, button");
  (firstField || closeBtn).focus();
  return handle;
}

export function confirmDialog(message, opts = {}) {
  return new Promise((resolve) => {
    let done = false;
    const finish = (value) => {
      if (done) return;
      done = true;
      resolve(value);
    };
    const okBtn = btn(opts.okText || "Подтвердить", opts.danger ? "warn" : "primary", () => {
      modal.close();
      finish(true);
    });
    const cancelBtn = btn("Отмена", "ghost", () => {
      modal.close();
      finish(false);
    });
    const content = el("div", { class: "stack" },
      el("p", { text: message }),
      el("div", { class: "row" }, okBtn, cancelBtn));
    const modal = openModal({ title: opts.title || "Подтверждение", content, onClose: () => finish(false) });
    okBtn.focus();
  });
}

export function toast(text, kind) {
  const root = document.getElementById("toast-root");
  const node = el("div", { class: "toast" + (kind ? " toast--" + kind : ""), text: String(text) });
  root.append(node);
  window.setTimeout(() => node.remove(), 4200);
}

export function emptyState(opts) {
  const kids = [el("div", { class: "empty__icon", text: "◎" }), el("h3", { text: opts.title || "Пока пусто" })];
  if (opts.text) kids.push(el("p", { class: "muted", text: opts.text }));
  if (opts.actionText && opts.onAction) kids.push(btn(opts.actionText, "primary", opts.onAction));
  return el("div", { class: "card empty" }, ...kids);
}

export function retryCard(message, onRetry) {
  return emptyState({
    title: "Не удалось загрузить раздел",
    text: message || "Проверьте соединение и попробуйте ещё раз.",
    actionText: "Повторить",
    onAction: onRetry,
  });
}

export function skeleton(variant) {
  const box = el("div", { class: "skeleton", attrs: { "aria-hidden": "true" } });
  box.append(el("div", { class: "skeleton__bar skeleton__bar--title" }));
  const rows = variant === "table" ? 5 : 3;
  for (let i = 0; i < rows; i += 1) {
    const cls = variant === "table" ? "skeleton__bar" : "skeleton__bar skeleton__bar--wide";
    box.append(el("div", { class: cls }));
  }
  return box;
}
