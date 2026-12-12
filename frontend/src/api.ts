export type Language = 'hi' | 'ml' | 'en';
export type JobStatus = 'pending' | 'review' | 'running' | 'done' | 'failed' | 'cancelled';

export interface Job {
  job_id: string;
  status: JobStatus;
  filename: string | null;
  language: Language | null;
  stage: string | null;
  progress: number;
  stages_completed: string[];
  error: { message?: string; hint?: string } | null;
  fake_mode: boolean;
  auto_lyrics: boolean;
}

export interface Word {
  line_index: number;
  word_index: number;
  source_text: string;
  display_text: string;
  override_text: string | null;
  start: number;
  end: number;
  is_flagged: boolean;
}

export interface LyricsLine {
  line_index: number;
  words: Word[];
  is_blank: boolean;
}

export interface WordEdit {
  line_index: number;
  word_index: number;
  text?: string;
  start?: number;
  end?: number;
}

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

export async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, options);
  const payload = await response.json().catch(() => undefined);
  if (!response.ok) {
    const detail = payload?.detail ?? payload?.message;
    const message =
      typeof detail === 'string'
        ? detail
        : Array.isArray(detail)
          ? detail.map((item) => item.msg).join(' ')
          : `The request failed (${response.status}).`;
    const hint = payload?.hint ? ` ${payload.hint}` : '';
    throw new ApiError(message + hint, response.status);
  }
  return payload as T;
}

export const jobPath = (id: string) => `/jobs/${encodeURIComponent(id)}`;
