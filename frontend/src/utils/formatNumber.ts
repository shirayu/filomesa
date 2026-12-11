export const formatNumber = (value: number, locale = "en"): string => new Intl.NumberFormat(locale).format(value);
