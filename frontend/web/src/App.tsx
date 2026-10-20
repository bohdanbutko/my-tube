import { QueryClientProvider } from "@tanstack/react-query";
import { useEffect } from "react";
import { createBrowserRouter, RouterProvider } from "react-router";

import { startSession } from "@/features/auth/session";
import { queryClient } from "@/lib/query-client";
import { routes } from "@/routes";

const router = createBrowserRouter(routes);

export default function App() {
  useEffect(() => {
    void startSession();
  }, []);

  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  );
}
