import { create } from "zustand";

export type SessionStatus = "loading" | "signed-in" | "guest";

interface SessionState {
  status: SessionStatus;
  /** Only in memory: a script of the page must not find the token in a storage (decisions 0019 and 0034). */
  accessToken: string | null;
  setSignedIn: (accessToken: string) => void;
  setGuest: () => void;
}

export const useSession = create<SessionState>()((set) => ({
  status: "loading",
  accessToken: null,
  setSignedIn: (accessToken) => set({ status: "signed-in", accessToken }),
  setGuest: () => set({ status: "guest", accessToken: null }),
}));
