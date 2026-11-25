import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { FloatingField } from "@/features/auth/FloatingField";
import { SubmitButton } from "@/features/auth/SubmitButton";
import { FloatingTextarea } from "@/features/upload/FloatingTextarea";

import { saveDetails } from "./details";

const schema = z.object({
  title: z
    .string()
    .trim()
    .min(1, "A title has 1 to 100 characters.")
    .max(100, "A title has 1 to 100 characters."),
  description: z.string().trim().max(5000, "A description has at most 5000 characters."),
});
type Values = z.infer<typeof schema>;

const FAILURES = {
  "not-the-author": "Only the author can change this video.",
  "not-found": "This video is not available.",
  unavailable: "Something went wrong. Try again in a moment.",
} as const;

/** The form of the author: the title and the description of the video, set whole. `onSaved` is told when the catalog has them. */
export function EditDetails({
  videoId,
  title,
  description,
  onSaved,
  onCancel,
}: {
  videoId: string;
  title: string;
  description: string;
  onSaved: () => void;
  onCancel: () => void;
}) {
  const [failure, setFailure] = useState<string>();
  const { register, handleSubmit, setError, formState } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { title, description },
  });
  const submit = handleSubmit(async (values) => {
    setFailure(undefined);
    const result = await saveDetails(videoId, values.title, values.description);
    if (result === "saved") return onSaved();
    if (result === "invalid") setError("title", { message: "A title has 1 to 100 characters." });
    else setFailure(FAILURES[result]);
  });

  return (
    <form
      noValidate
      onSubmit={(event) => void (event.preventDefault(), submit())}
      className="space-y-3"
    >
      <FloatingField label="Title" error={formState.errors.title?.message} {...register("title")} />
      <FloatingTextarea
        label="Description"
        error={formState.errors.description?.message}
        {...register("description")}
      />
      {failure && (
        <p role="alert" className="px-1 text-sm text-destructive">
          {failure}
        </p>
      )}
      <div className="flex gap-3">
        <SubmitButton busy={formState.isSubmitting}>Save</SubmitButton>
        <button
          type="button"
          onClick={onCancel}
          className="h-12 shrink-0 rounded-full border border-input px-6 transition-colors hover:bg-muted"
        >
          Cancel
        </button>
      </div>
    </form>
  );
}
