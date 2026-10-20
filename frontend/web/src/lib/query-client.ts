import { QueryClient } from "@tanstack/react-query";

/** The cache of the data of the services (server state). It is cleared when the user logs out. */
export const queryClient = new QueryClient();
