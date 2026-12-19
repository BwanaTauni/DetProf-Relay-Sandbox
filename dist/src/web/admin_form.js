// Общие элементы панелей админки: подписи, поля, кнопки и сообщения.

export function status(text, isError) {
  const node = document.createElement("p");
  node.className = isError ? "admin__error" : "admin__hint";
  node.textContent = text;
  return node;
}

export function input(name, value, type) {
  const node = document.createElement("input");
  node.className = "search__input";
  node.name = name;
  node.type = type || "text";
  node.value = value === undefined || value === null ? "" : value;
  return node;
}

export function checkbox(checked) {
  const node = document.createElement("input");
  node.type = "checkbox";
  node.checked = Boolean(checked);
  return node;
}

export function select(name, options, value) {
  const node = document.createElement("select");
  node.className = "search__input";
  node.name = name;
  options.forEach(([optionValue, caption]) => {
    const item = document.createElement("option");
    item.value = String(optionValue);
    item.textContent = caption;
    if (String(optionValue) === String(value)) {
      item.selected = true;
    }
    node.append(item);
  });
  return node;
}

export function label(caption, node) {
  const wrap = document.createElement("label");
  wrap.className = "admin__field";
  const span = document.createElement("span");
  span.textContent = caption;
  wrap.append(span, node);
  return wrap;
}

export function action(caption, onClick, modifier) {
  const node = document.createElement("button");
  node.type = "button";
  node.className = modifier || "btn";
  node.textContent = caption;
  node.addEventListener("click", onClick);
  return node;
}

export function block(children) {
  const box = document.createElement("div");
  box.className = "admin__block";
  children.filter(Boolean).forEach((child) => box.append(child));
  return box;
}
