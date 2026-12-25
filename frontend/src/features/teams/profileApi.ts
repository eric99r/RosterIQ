const root = "/api/v1/profiles";

export async function profileRequest<T>(
  path: string,
  data?: unknown,
): Promise<T> {
  const response = await fetch(root + path, {
    method: data === undefined ? "GET" : "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(data),
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const detail = payload?.detail;
    if (Array.isArray(detail)) {
      const errors = detail.map((error: { loc?: string[]; msg?: string }) =>
        [error.loc?.filter((part) => part !== "body").join("."), error.msg]
          .filter(Boolean)
          .join(" — "),
      );
      throw new Error(errors.join("\n"));
    }
    throw new Error(
      typeof detail === "string"
        ? detail
        : `Request failed (${response.status})`,
    );
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const callbackMessages: Record<string, string> = {
  connected: "Yahoo connected. Find your NBA team below.",
  denied: "Yahoo authorization was declined. You can try again.",
  invalid_state: "Yahoo authorization expired or was invalid. Start again.",
  access_denied:
    "Yahoo denied Fantasy Sports API access. Check app approval and permissions.",
  rate_limited: "Yahoo rate limit reached. Try again later.",
  failed:
    "Yahoo authorization failed. Check the approved app configuration and reconnect.",
};

export function yahooCallbackResult() {
  const outcome = new URLSearchParams(window.location.search).get("yahoo");
  return outcome && Object.hasOwn(callbackMessages, outcome) ? outcome : "";
}
