import type { Slide } from "../../types/api";
import { SlideBlocks } from "./SlideBlocks";

export function SlideList({ lectureId, slides }: { lectureId: number; slides: Slide[] }) {
  const image = (n: number, size: "thumb" | "full") => `/api/lectures/${lectureId}/slides/${n}/image?size=${size}`;
  return (
    <ul className="divide-y divide-line rounded-sm border border-line">
      {slides.map((slide) => (
        <li key={slide.number} className="flex flex-col gap-3 px-4 py-3 sm:flex-row">
          {slide.has_image ? (
            <a
              href={image(slide.number, "full")}
              target="_blank"
              rel="noreferrer"
              className="block shrink-0 self-start rounded-sm border border-line"
            >
              <img
                src={image(slide.number, "thumb")}
                alt={`Slide ${slide.number}`}
                loading="lazy"
                className="block h-auto w-full max-w-80 sm:w-40"
              />
            </a>
          ) : (
            <div className="flex aspect-video w-full max-w-80 shrink-0 items-center justify-center self-start rounded-sm border border-line bg-paper-2 text-xs text-ink-muted sm:w-40">
              No preview
            </div>
          )}
          <div className="min-w-0 flex-1">
            <div className="mb-1.5 flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs text-ink-muted">{slide.number}</span>
              {slide.needs_vision ? (
                <span className="rounded-sm border border-line bg-paper-2 px-1.5 py-0.5 text-xs font-medium">
                  Needs image reading
                </span>
              ) : null}
            </div>
            <SlideBlocks blocks={slide.blocks} />
          </div>
        </li>
      ))}
    </ul>
  );
}
