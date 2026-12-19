// Блок залов клуба: карточки с фотографией, адресом и описанием.

import { fetchGyms, publicUrl } from "./db.js";

function photo(gym) {
  const img = document.createElement("img");
  img.className = "card__photo";
  img.src = publicUrl(gym.photo_url);
  img.alt = gym.name || "Зал клуба";
  img.loading = "lazy";
  return img;
}

function paragraph(className, text) {
  const node = document.createElement("p");
  node.className = className;
  node.textContent = text || "";
  return node;
}

function card(gym) {
  const article = document.createElement("article");
  article.className = "card";
  if (gym.photo_url) {
    article.append(photo(gym));
  }
  const body = document.createElement("div");
  body.className = "card__body";
  const title = document.createElement("h3");
  title.className = "card__title";
  title.textContent = gym.name || "Зал";
  body.append(title);
  body.append(paragraph("card__text", gym.address));
  body.append(paragraph("card__text", gym.description));
  article.append(body);
  return article;
}

export async function renderGyms(state) {
  const list = document.getElementById("gyms-list");
  if (!list) {
    return;
  }
  try {
    state.gyms = await fetchGyms();
  } catch (error) {
    list.textContent = "Не удалось загрузить залы.";
    console.warn("Магма: залы", error);
    return;
  }
  list.textContent = "";
  if (!state.gyms.length) {
    list.textContent = "Залы скоро появятся.";
    return;
  }
  state.gyms.forEach((gym) => list.append(card(gym)));
}
