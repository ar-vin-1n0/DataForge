import { useState, useEffect } from "react";
export function useDebounce<T>(value: T, delay = 200) {
  const [result, set] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => set(value), delay);
    return () => clearTimeout(id);
  }, [value, delay]);
  return result;
}
