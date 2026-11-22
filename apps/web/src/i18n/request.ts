import { getRequestConfig } from "next-intl/server";

export default getRequestConfig(async ({ requestLocale }) => ({
  locale: (await requestLocale) ?? "en",
  messages: (await import("../../messages/en.json")).default,
}));
