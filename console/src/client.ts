export class RequestError extends Error {
  status: number;
  constructor(status: number) {
    const notice: Record<number, string> = {
      400: "Check the fields and try again.",
      401: "Your session has ended. Please sign in again.",
      403: "Access denied. Check your details or sign in again for a fresh code.",
      429: "Too many requests. Wait a minute and try again.",
    };
    super(
      notice[status] ??
        "Cannot reach Loopwell. Check the local service and try again.",
    );
    this.status = status;
  }
}
export async function api<T>(
  action: string,
  body: object = {},
  token?: string,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch("/api/v1/" + action, {
      method: "POST",
      credentials: "omit",
      mode: "same-origin",
      redirect: "error",
      cache: "no-store",
      signal: AbortSignal.timeout(12000),
      headers: {
        "Content-Type": "application/json",
        "X-Loopwell": "1",
        ...(token ? { Authorization: "Bearer " + token } : {}),
      },
      body: JSON.stringify(body),
    });
  } catch {
    throw new RequestError(0);
  }
  if (!response.ok) throw new RequestError(response.status);
  return response.json();
}
export function problem(error: unknown) {
  return error instanceof RequestError
    ? error.message
    : "Something went wrong. Try again.";
}

export type Call = <T>(action: string, body?: object) => Promise<T>;
export function authorised(
  token: string,
  exit: (expired?: boolean) => void,
): Call {
  return async <T>(action: string, body: object = {}) => {
    try {
      return await api<T>(action, body, token);
    } catch (e) {
      if (e instanceof RequestError && e.status === 401) exit(true);
      throw e;
    }
  };
}
