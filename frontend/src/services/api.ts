export class ApiError extends Error {
  status: number;
  code: string;
  fields?: Record<string, string>;

  constructor(status: number, code: string, message: string, fields?: Record<string, string>) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.fields = fields;
  }
}

const NETWORK_MESSAGE = "Can't reach the server. Is the backend running?";
const PROXY_DOWN_STATUSES = new Set([502, 503, 504]);

function networkError(): ApiError {
  return new ApiError(0, "network_error", NETWORK_MESSAGE);
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return undefined;
  }
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (init.body !== undefined && init.body !== null && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`/api${path}`, { ...init, headers });
  } catch {
    throw networkError();
  }

  if (response.status === 204) return undefined as T;

  const body = await readJson(response);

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

  return body as T;
}
