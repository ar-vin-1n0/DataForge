export function csrf() {
  return (
    document.cookie
      .split("; ")
      .find((v) => v.startsWith("__Host-dataforge-csrf="))
      ?.split("=")[1] || ""
  );
}
