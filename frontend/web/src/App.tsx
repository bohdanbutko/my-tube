import { QueryClientProvider } from "@tanstack/react-query";
import { useEffect } from "react";
import { createBrowserRouter, RouterProvider } from "react-router";

import { startSession } from "@/features/auth/session";
import { HomePage } from "@/features/home/HomePage";
import { queryClient } from "@/lib/query-client";

const router = createBrowserRouter([{ path: "/", element: <HomePage /> }]);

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
