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

  if (response.status === 204) return undefined as T;

  const parsed = await readJson(response);
  const body = parsed.value;

  if (!response.ok) {
    const error = (body as { error?: { code?: string; message?: string; fields?: Record<string, string> } } | undefined)?.error;
    if (error && typeof error.code === "string") {
      throw new ApiError(response.status, error.code, error.message ?? response.statusText, error.fields);
    }
    if (PROXY_DOWN_STATUSES.has(response.status)) throw networkError();
    throw new ApiError(
      response.status,
      `http_${response.status}`,
      response.statusText || `Request failed (${response.status}).`,
    );
  }

  if (!parsed.ok) {
    throw new ApiError(
      response.status,
      "invalid_response",
      "The server sent a response the app couldn't read.",
    );
  }

  return body as T;
}
