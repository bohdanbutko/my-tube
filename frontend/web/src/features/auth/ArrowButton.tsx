import { ArrowRight, LoaderCircle } from "lucide-react";
import type { ComponentProps } from "react";

/** The round arrow button that submits an Apple-style form; `busy` swaps the arrow for a spinner. */
export function ArrowButton({ busy, ...button }: ComponentProps<"button"> & { busy?: boolean }) {
  return (
    <button
      type="submit"
      disabled={busy}
      className="flex size-11 items-center justify-center rounded-full bg-primary text-primary-foreground transition-transform hover:scale-105 active:scale-95 disabled:opacity-60"
      {...button}
    >
      {busy ? <LoaderCircle className="size-5 animate-spin" /> : <ArrowRight className="size-5" />}
    </button>
  );
}
