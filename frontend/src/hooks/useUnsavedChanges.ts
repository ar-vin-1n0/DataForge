import { useEffect } from "react";
export function useUnsavedChanges(dirty: boolean) {
  useEffect(() => {
    if (!dirty) return;
    function close(e: BeforeUnloadEvent) {
      e.preventDefault();
      e.returnValue = "";
    }
    function link(e: MouseEvent) {
      if (
        e.target instanceof Element &&
        e.target.closest("a[href]") &&
        !confirm("Leave and discard unsaved changes?")
      ) {
        e.preventDefault();
        e.stopPropagation();
      }
    }
    window.addEventListener("beforeunload", close);
    document.addEventListener("click", link, true);
    return () => {
      window.removeEventListener("beforeunload", close);
      document.removeEventListener("click", link, true);
    };
  }, [dirty]);
}
