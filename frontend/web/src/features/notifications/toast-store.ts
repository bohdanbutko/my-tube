import { create } from "zustand";

import type { NotificationEvent } from "./stream";

interface ToastState {
  toasts: NotificationEvent[];
  add: (toast: NotificationEvent) => void;
  dismiss: (id: string) => void;
}

/** What the user has been told and has not dismissed yet. */
export const useToasts = create<ToastState>()((set) => ({
  toasts: [],
  add: (toast) =>
    set((state) => ({ toasts: [...state.toasts.filter((t) => t.id !== toast.id), toast] })),
  dismiss: (id) => set((state) => ({ toasts: state.toasts.filter((t) => t.id !== id) })),
}));
