export class ApiError extends Error {
  status: number;
  code: string;
  fields?: Record<string, string>;

  constructor(status: number, code: string, message: string, fields?: Record<string, string>, cause?: unknown) {
    super(message, cause === undefined ? undefined : { cause });
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.fields = fields;
  }
}

const NETWORK_MESSAGE = "Can't reach the server. Is the backend running?";
const PROXY_DOWN_STATUSES = new Set([502, 503, 504]);

function networkError(cause?: unknown): ApiError {
  return new ApiError(0, "network_error", NETWORK_MESSAGE, undefined, cause);
}

async function readJson(response: Response): Promise<{ ok: boolean; value?: unknown }> {
  try {
    return { ok: true, value: await response.json() };
  } catch {
    return { ok: false };
  }
}

export async function toApiError(response: Response): Promise<ApiError> {
  const { value } = await readJson(response);
  const error = (value as { error?: { code?: string; message?: string; fields?: Record<string, string> } } | undefined)?.error;
  if (error && typeof error.code === "string") {
    return new ApiError(response.status, error.code, error.message ?? response.statusText, error.fields);
  }
  if (PROXY_DOWN_STATUSES.has(response.status)) return networkError();
  return new ApiError(
    response.status,
    `http_${response.status}`,
    response.statusText || `Request failed (${response.status}).`,
  );
}

let onUnauthorized: () => void = () => {};
/** App registers what a mid-session 401 does (clear cache, go to /login). */
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}
// Login, signup and me answer 401 as part of normal flow.
function unauthorized(path: string, response: Response) {
  if (response.status === 401 && !path.startsWith("/auth/")) onUnauthorized();
}

export interface StreamEvent {
  event: string;
  data: unknown;
}

/** POSTs JSON and yields server-sent events as they arrive. */
export async function* apiStream(path: string, body: unknown, signal?: AbortSignal): AsyncGenerator<StreamEvent> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method: "POST",
      headers: { Accept: "text/event-stream", "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (signal?.aborted || (error instanceof DOMException && error.name === "AbortError")) throw error;
    throw networkError(error);
  }
  unauthorized(path, response);
  if (!response.ok) throw await toApiError(response);
  if (!response.body) throw networkError();

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  const parse = (block: string): StreamEvent | null => {
    let event = "message";
    const data: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
    }
    if (data.length === 0) return null;
    try {
      return { event, data: JSON.parse(data.join("\n")) };
    } catch {
      return null;
    }
  };
  try {
    for (;;) {
      const { done, value } = await reader.read();
      buffer += decoder.decode(value, { stream: !done }).replace(/\r\n/g, "\n");
      let end: number;
      while ((end = buffer.indexOf("\n\n")) !== -1) {
        const parsed = parse(buffer.slice(0, end));
        buffer = buffer.slice(end + 2);
        if (parsed) yield parsed;
      }
      if (done) break;
    }
  } catch (error) {
    if (signal?.aborted || (error instanceof DOMException && error.name === "AbortError")) throw error;
    throw networkError(error);
  } finally {
    reader.cancel().catch(() => {});
  }
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (!headers.has("Accept")) headers.set("Accept", "application/json");
  if (typeof init.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`/api${path}`, { ...init, headers });
  } catch (error) {
    if (init.signal?.aborted || (error instanceof DOMException && error.name === "AbortError")) {
      throw error;
    }
    throw networkError(error);
  }

  unauthorized(path, response);
  if (response.status === 204) return undefined as T;
  if (!response.ok) throw await toApiError(response);

  const parsed = await readJson(response);
  const body = parsed.value;

  if (!parsed.ok) {
    throw new ApiError(
      response.status,
      "invalid_response",
      "The server sent a response the app couldn't read.",
    );
  }

  return body as T;
}
