import { formatInterval } from "../../lib/interval";
import { Button } from "../ui/Button";

const RATING_LABELS = ["Blackout", "Wrong", "Almost", "Hard", "Good", "Easy"];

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
