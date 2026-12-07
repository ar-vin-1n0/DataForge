import { csrf } from "./csrf";
import { setAccess } from "./tokenManager";
let refreshing: Promise<boolean> | undefined;
export async function refresh() {
  if (!csrf()) return false;
  if (!refreshing) {
    const rotate = async () => {
      const res = await fetch("/api/v1/auth/refresh", {
        method: "POST",
        headers: { "X-CSRF-Token": csrf() },
        credentials: "same-origin",
      });
      if (res.status === 401 || res.status === 403) return false;
      if (!res.ok) throw new Error("Session service unavailable. Try again.");
      setAccess((await res.json()).access_token);
      return true;
    };
    const serialized = async () =>
      navigator.locks
        ? await navigator.locks.request("dataforge-refresh", rotate)
        : await rotate();
    refreshing = serialized().finally(() => {
      refreshing = undefined;
    });
  }
  return refreshing;
}
