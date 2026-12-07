import { getAccess, setAccess } from "./tokenManager";
import { csrf } from "./csrf";
import { refresh } from "./refreshManager";
import { ApiError } from "./errors";
export { queryClient } from "../app/queryClient";
export { csrf, setAccess, refresh, ApiError };
export async function request(
  path: string,
  method = "GET",
  data?: unknown,
  authenticated = true,
) {
  const send = () => {
    const access = getAccess();
    return fetch("/api/v1" + path, {
      method,
      credentials: "same-origin",
      headers: {
        ...(access && authenticated
          ? { Authorization: "Bearer " + access }
          : {}),
        ...(data !== undefined && !(data instanceof FormData)
          ? { "Content-Type": "application/json" }
          : {}),
        ...(path === "/auth/logout" ? { "X-CSRF-Token": csrf() } : {}),
      },
      body:
        data instanceof FormData
          ? data
          : data === undefined
            ? undefined
            : JSON.stringify(data),
    });
  };
  let res = await send();
  if (res.status === 401 && authenticated && path != "/auth/logout") {
    if (await refresh()) res = await send();
    if (res.status === 401) {
      setAccess("");
      window.dispatchEvent(new Event("session-ended"));
    }
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const msg = body.detail;
    throw new ApiError(
      res.status,
      typeof msg === "string"
        ? msg
        : Array.isArray(msg)
          ? msg.map((i) => i.loc?.slice(1).join(".") + " " + i.msg).join("; ")
          : "Request failed (" + res.status + ")",
    );
  }
  return res;
}
export async function api<T = any>(
  path: string,
  method = "GET",
  body?: unknown,
  auth = true,
): Promise<T> {
  const res = await request(path, method, body, auth);
  return res.status === 204 ? (undefined as T) : res.json();
}
export async function download(path: string, name: string) {
  const url = URL.createObjectURL(await (await request(path)).blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
