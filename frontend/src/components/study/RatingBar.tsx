import { formatInterval } from "../../lib/interval";
import { Button } from "../ui/Button";

const RATING_LABELS = ["Blackout", "Wrong", "Almost", "Hard", "Good", "Easy"];

function spokenInterval(days: number) {
  const unit = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;
  const one = (n: number) => Number(n.toFixed(1));
  if (days >= 365) return unit(one(days / 365), "year");
  if (days >= 30) return unit(one(days / 30), "month");
  return unit(days, "day");
}

export function RatingBar({
  previews,
  disabled,
  onRate,
}: {
  previews: Record<string, number>;
  disabled: boolean;
  onRate: (rating: number) => void;
}) {
  return (
    <div role="group" aria-label="Rate this card" className="grid grid-cols-2 gap-2 sm:grid-cols-6">
      {RATING_LABELS.map((label, n) => (
        <Button
          key={n}
          variant={n === 4 ? "primary" : "secondary"}
          disabled={disabled}
          onClick={() => onRate(n)}
          className="py-1.5"
          aria-label={`${n} ${label}${previews[String(n)] === undefined ? "" : `, next in ${spokenInterval(previews[String(n)])}`}`}
        >
          <span>
            {n} {label} ·{" "}
            <span className="font-mono text-xs">{previews[String(n)] === undefined ? "" : formatInterval(previews[String(n)])}</span>
          </span>
        </Button>
      ))}
    </div>
  );
}
