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
}
