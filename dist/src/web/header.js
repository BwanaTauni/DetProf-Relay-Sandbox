// Шапка: кнопка входа, закрытие мобильного меню и подсветка текущего раздела.

function openAdmin() {
  window.location.hash = "#admin";
}

function closeMenu() {
  const nav = document.getElementById("main-nav");
  const burger = document.getElementById("burger");
  if (!nav || !burger) {
    return;
  }
  nav.classList.remove("nav--open");
  burger.setAttribute("aria-expanded", "false");
}

function setupLogin(state) {
  const button = document.getElementById("login-button");
  if (!button) {
    return;
  }
  button.addEventListener("click", openAdmin);
  if (state && state.session) {
    button.textContent = "Кабинет";
  }
}

function setupShortcuts() {
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      closeMenu();
    }
  });
  document.addEventListener("click", (event) => {
    const header = document.getElementById("top");
    if (header && !header.contains(event.target)) {
      closeMenu();
    }
  });
}

function menuLinks() {
  return Array.from(document.querySelectorAll(".nav__link"));
}

function highlight(entry, links) {
  links.forEach((link) => {
    const same = link.getAttribute("href") === `#${entry.target.id}`;
    link.classList.toggle("nav__link--active", same);
  });
}

function watchSections() {
  const links = menuLinks();
  if (!links.length || !("IntersectionObserver" in window)) {
    return;
  }
  const sections = links
    .map((link) => link.getAttribute("href") || "")
    .filter((href) => href.startsWith("#") && href.length > 1)
    .map((href) => document.querySelector(href))
    .filter(Boolean);
  if (!sections.length) {
    return;
  }
  const observer = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) {
        highlight(entry, links);
      }
    });
  }, { rootMargin: "-45% 0px -45% 0px" });
  sections.forEach((section) => observer.observe(section));
}

export function renderHeader(state) {
  setupLogin(state);
  setupShortcuts();
  watchSections();
}
