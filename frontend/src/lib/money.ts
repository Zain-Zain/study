/** Formats a decimal string from the API. Tiny amounts keep up to 4 decimals so they don't read as $0.00. */
export function formatUsd(value: string): string {
  const n = Number(value);
  if (!Number.isFinite(n) || n === 0) return "$0.00";
  if (n >= 1) return `$${n.toFixed(2)}`;
  const text = n.toFixed(n < 0.01 ? 4 : 3);
  if (Number(text) === 0) return "<$0.0001";
  return `$${text.replace(/(\.\d{2}\d*?)0+$/, "$1")}`;
}

// shortcut: fixed rate, not live; bump it if the pound moves a lot
export const USD_TO_GBP = 0.75;

/** The API's USD amount shown in pounds. */
export function formatGbp(usd: string): string {
  return formatUsd(String(Number(usd) * USD_TO_GBP)).replace("$", "£");
}
