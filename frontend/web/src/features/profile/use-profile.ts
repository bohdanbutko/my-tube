import { useQuery } from "@tanstack/react-query";

import { fetchProfile } from "./profile";

export const PROFILE_POLL_MS = 2000;

/** The profile of a user (null when there is none yet); nothing is asked while the id is not known. */
export function useProfile(userId: string | null) {
  return useQuery({
    queryKey: ["profile", userId],
    queryFn: () => fetchProfile(userId ?? ""),
    enabled: userId !== null,
    staleTime: 60_000,
    // the profile is made from the event of the sign-up, a moment after it: ask again until it is there
    refetchInterval: (query) => (query.state.data === null ? PROFILE_POLL_MS : false),
  });
}
