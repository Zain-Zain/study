function oneDecimal(n: number) {
  return n.toFixed(1).replace(/\.0$/, "");
}

/** 1 -> "1d", 37 -> "1.2mo", 400 -> "1.1y". */
export function formatInterval(days: number): string {
  if (days >= 365) return `${oneDecimal(days / 365)}y`;
  if (days >= 30) return `${oneDecimal(days / 30)}mo`;
  return `${days}d`;
}
