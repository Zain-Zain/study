export interface Health {
  status: string;
  database: string;
  ai: { configured: boolean; model: string };
}

export interface Subject {
  id: number;
  name: string;
  created_at: string;
  updated_at: string;
}

export interface Progress {
  done: number;
  total: number;
}

export interface LectureWarning {
  slide: number | null;
  code: string;
  message: string;
}

export type LectureStatusValue = "queued" | "processing" | "ready" | "failed";

export interface Lecture {
  id: number;
  subject_id: number;
  title: string;
  original_filename: string;
  page_count: number;
  size_bytes: number;
  status: LectureStatusValue;
  error: string | null;
  needs_vision_count: number;
  vision_read_count: number;
  progress: Progress | null;
  created_at: string;
  updated_at: string;
}

export type LectureUpload = Lecture & { reused: boolean };
export type LectureDetail = Lecture & { warnings: LectureWarning[] };

export interface Block {
  type: "heading" | "paragraph" | "bullet" | "code" | "table";
  text: string;
  level: number | null;
  rows: string[][] | null;
}

export interface Slide {
  number: number;
  text: string;
  blocks: Block[];
  char_count: number;
  image_coverage: number;
  needs_vision: boolean;
  has_image: boolean;
  vision_text: string | null;
  vision_description: string | null;
  vision_error: string | null;
}

export interface ReadingJob {
  status: "queued" | "running" | "done" | "failed" | string;
  progress: Progress;
  error: string | null;
}

export interface Reading {
  configured: boolean;
  flagged: number;
  read: number;
  unread: number;
  estimated_cost_usd: string;
  worst_case_cost_usd: string;
  budget: { cap_usd: string; spent_usd: string; remaining_usd: string };
  job: ReadingJob | null;
}

export interface AiStatus {
  configured: boolean;
  model: string;
  monthly_cap_usd: string;
  spent_usd: string;
  remaining_usd: string;
}

export interface Usage {
  month: string;
  totals: {
    calls: number;
    input_tokens: number;
    output_tokens: number;
    cache_creation_input_tokens: number;
    cache_read_input_tokens: number;
    cost_usd: string;
  };
  by_operation: { operation: string; calls: number; input_tokens: number; output_tokens: number; cost_usd: string }[];
  by_day: { date: string; calls: number; cost_usd: string }[];
  budget: { app_cap_usd: string; app_spent_usd: string; user_cap_usd: string | null; user_spent_usd: string };
}

export interface DeckCounts {
  draft: number;
  approved: number;
  rejected: number;
}

export interface Deck {
  id: number;
  subject_id: number;
  name: string;
  counts: DeckCounts;
}

export type CardStatus = "draft" | "approved" | "rejected";
export type CardType = "qa" | "cloze";

export interface Card {
  id: number;
  deck_id: number;
  lecture_id: number | null;
  lecture_title: string | null;
  source_slides: number[];
  type: CardType;
  front: string;
  back: string;
  status: CardStatus;
  origin: "ai" | "user";
  support: "supported" | "weak";
  created_at: string;
  updated_at: string;
}

export interface CardInput {
  type: CardType;
  front: string;
  back: string;
}
