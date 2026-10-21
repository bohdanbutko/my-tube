import { cn } from "cn";
import { useId } from "react";
import type { ComponentProps } from "react";

type Props = Omit<ComponentProps<"input">, "placeholder"> & {
  label: string;
  error?: string;
};

/** The look of the fields of the forms: shared by the input, the text area, and whatever else floats its label. */
export const fieldClass = (error?: string) =>
  cn(
    "peer w-full rounded-xl border bg-background px-4 pt-5 text-base outline-none transition-shadow",
    "focus:border-primary focus:ring-4 focus:ring-primary/15",
    error ? "border-destructive" : "border-input",
  );

export const labelClass = cn(
  "pointer-events-none absolute left-4 top-4 origin-left text-base text-muted-foreground transition-transform duration-200",
  "peer-focus:-translate-y-2.5 peer-focus:scale-75 peer-not-placeholder-shown:-translate-y-2.5 peer-not-placeholder-shown:scale-75",
);

/** An input whose label sits inside it and floats up when the field has focus or a value (the Apple way). */
export function FloatingField({ label, error, className, ...input }: Props) {
  const id = useId();
  return (
    <div className={className}>
      <div className="relative">
        <input
          {...input}
          id={id}
          placeholder=" "
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${id}-error` : undefined}
          className={cn(fieldClass(error), "h-14")}
        />
        <label htmlFor={id} className={labelClass}>
          {label}
        </label>
      </div>
      {error && (
        <p id={`${id}-error`} className="mt-1.5 px-1 text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}
