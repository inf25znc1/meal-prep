/** All UI strings live here (single place, ready for i18n). */
export const uk = {
  appName: "Meal Prep",
  hello: {
    title: "Привіт! 👋",
    subtitle: "Застосунок для meal prep. Зараз це технічна заглушка етапу 0.",
    awaitingDesign: "Екран чекає дизайну",
    engineLabel: "Engine",
    engineOk: (value: number) => `працює (приклад округлення: ${value} ккал)`,
    supabaseLabel: "Supabase",
    supabaseNotConfigured: "не налаштовано (немає ключів у .env.local)",
    supabaseChecking: "перевіряю…",
    supabaseOk: "підключено",
    supabaseError: "немає з’єднання",
    retry: "Перевірити ще раз",
  },
  notFound: {
    title: "Сторінку не знайдено",
    backHome: "На головну",
  },
} as const;
