import ErrorBoundary from "./components/feedback/ErrorBoundary";
import { createRoot } from "react-dom/client";
import { RouterProvider, createBrowserRouter } from "react-router-dom";
import { QueryClientProvider } from "@tanstack/react-query";
import { queryClient } from "./api/client";
import App from "./app/App";
import "@fontsource-variable/inter/wght.css";
import "@fontsource-variable/jetbrains-mono/wght.css";
import "./styles/globals.css";
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={queryClient}>
    <ErrorBoundary>
      <RouterProvider
        router={createBrowserRouter([{ path: "*", element: <App /> }])}
      />
    </ErrorBoundary>
  </QueryClientProvider>,
);
