import { cn } from "cn";
import { LoaderCircle } from "lucide-react";
import type { ComponentProps } from "react";

/** The wide pill under the fields that submits an Apple-style form; `busy` swaps the text for a spinner. */
export function SubmitButton({
  busy,
  children,
  className,
  ...button
}: ComponentProps<"button"> & { busy?: boolean }) {
  return (
    <button
      type="submit"
      disabled={busy}
      className={cn(
        "flex h-12 w-full items-center justify-center rounded-full bg-primary text-base font-medium text-primary-foreground transition-transform hover:opacity-90 active:scale-[0.98] disabled:opacity-60",
        className,
      )}
      {...button}
    >
      {busy ? <LoaderCircle className="size-5 animate-spin" /> : children}
    </button>
  );
}
