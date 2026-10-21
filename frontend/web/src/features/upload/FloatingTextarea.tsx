import { cn } from "cn";
import { useId } from "react";
import type { ComponentProps } from "react";

import { fieldClass, labelClass } from "@/features/auth/FloatingField";

type Props = Omit<ComponentProps<"textarea">, "placeholder"> & { label: string; error?: string };

/** The text area with the label that floats up, like FloatingField. */
export function FloatingTextarea({ label, error, className, ...textarea }: Props) {
  const id = useId();
  return (
    <div className={className}>
      <div className="relative">
        <textarea
          {...textarea}
          id={id}
          placeholder=" "
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${id}-error` : undefined}
          className={cn(fieldClass(error), "min-h-28 resize-y pt-7")}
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
