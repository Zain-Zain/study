export type Variant = "primary" | "secondary" | "ghost" | "danger";

const variants: Record<Variant, string> = {
  primary: "bg-accent text-paper border-accent hover:bg-accent-hover hover:border-accent-hover",
  secondary: "bg-surface text-ink border-line shadow-xs hover:bg-hover hover:border-line-strong",
  ghost: "bg-transparent text-ink-muted border-transparent hover:bg-hover hover:text-ink",
  danger: "bg-danger text-paper border-danger hover:opacity-90",
};

/** Button styling, also used on router links that act like buttons. */
export const buttonClass = (variant: Variant = "secondary") =>
  `inline-flex min-h-8 items-center justify-center gap-1.5 rounded-sm border px-3 text-sm font-medium whitespace-nowrap transition-colors duration-150 disabled:pointer-events-none disabled:opacity-45 ${variants[variant]}`;
