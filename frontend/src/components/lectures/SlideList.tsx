import { TriangleAlert } from "lucide-react";
import type { Slide } from "../../types/api";
import { SlideBlocks } from "./SlideBlocks";

export function SlideList({ lectureId, slides }: { lectureId: number; slides: Slide[] }) {
  const image = (n: number, size: "thumb" | "full") => `/api/lectures/${lectureId}/slides/${n}/image?size=${size}`;
  return (
    <ul className="divide-y divide-line rounded-sm border border-line">
      {slides.map((slide) => (
        <li key={slide.number} id={`slide-${slide.number}`} className="flex scroll-mt-4 flex-col gap-3 px-4 py-3 sm:flex-row">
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
              {slide.vision_text !== null ? (
                <span className="rounded-sm border border-line bg-paper-2 px-1.5 py-0.5 text-xs font-medium">
                  Read by Claude
                </span>
              ) : slide.needs_vision ? (
                <span className="rounded-sm border border-line bg-paper-2 px-1.5 py-0.5 text-xs font-medium">
                  Needs image reading
                </span>
              ) : null}
            </div>
            <SlideBlocks blocks={slide.blocks} />
            {slide.vision_text !== null ? (
              <section className="mt-3 border-t border-line pt-2">
                <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-ink-muted">Read by Claude</h3>
                {slide.vision_text ? (
                  <p className="whitespace-pre-wrap break-words font-serif text-base">{slide.vision_text}</p>
                ) : null}
                {slide.vision_description ? (
                  <>
                    <p className="mt-2 text-xs font-medium text-ink-muted">What the slide shows</p>
                    <p className="whitespace-pre-wrap break-words text-sm text-ink-muted">{slide.vision_description}</p>
                  </>
                ) : null}
              </section>
            ) : null}
            {slide.vision_error ? (
              <p className="mt-2 flex items-start gap-1.5 text-sm text-ink-muted">
                <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
                <span>{slide.vision_error}</span>
              </p>
            ) : null}
          </div>
        </li>
      ))}
    </ul>
  );
}
