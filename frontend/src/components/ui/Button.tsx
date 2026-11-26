import type { ComponentProps } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";

const variants: Record<Variant, string> = {
  primary: "bg-accent text-paper border-accent hover:bg-accent-hover hover:border-accent-hover",
  secondary: "bg-paper text-ink border-line hover:bg-paper-2",
  ghost: "bg-transparent text-ink-muted border-transparent hover:bg-paper-2 hover:text-ink",
  danger: "bg-danger text-paper border-danger hover:opacity-90",
};

export function Button({
  variant = "secondary",
  className = "",
  type = "button",
  ...props
}: ComponentProps<"button"> & { variant?: Variant }) {
  return (
    <button
      type={type}
      className={`inline-flex min-h-8 items-center justify-center gap-1.5 rounded-sm border px-3 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${variants[variant]} ${className}`}
      {...props}
    />
  );
}
