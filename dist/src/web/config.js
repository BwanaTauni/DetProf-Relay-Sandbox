// Настройки подключения сайта к Supabase.
// Заполните два поля ниже значениями из панели вашего проекта Supabase.
// Публичный ключ (publishable / anon) безопасен для браузера: доступ к данным
// ограничивают политики безопасности в самой базе, а не этот файл.

export const SUPABASE_URL = "https://your-project.supabase.co";
export const SUPABASE_PUBLISHABLE_KEY = "заполните-публичный-ключ";

// Бакет хранилища, куда админка загружает логотип и фотографии залов.
export const MEDIA_BUCKET = "media";

// Адрес, который открывает визуальную админку.
export const ADMIN_HASH = "#admin";

// Название клуба на случай, пока не загрузились настройки из базы.
export const CLUB_FALLBACK = "Магма";
