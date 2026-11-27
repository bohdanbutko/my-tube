import { zodResolver } from "@hookform/resolvers/zod";
import { useEffect, useId } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { FloatingField } from "@/features/auth/FloatingField";
import { SubmitButton } from "@/features/auth/SubmitButton";

import { FloatingTextarea } from "./FloatingTextarea";
import { startUpload } from "./pending-uploads";

const schema = z.object({
  title: z.string().trim().min(1, "Enter a title.").max(100, "Use up to 100 characters."),
  description: z.string().max(5000, "Use up to 5000 characters."),
  file: z.custom<FileList>().refine((files) => files?.length === 1, "Choose a video file."),
});
type Values = z.infer<typeof schema>;

export interface Details {
  title: string;
  description: string;
}

const megabytes = (bytes: number) => `${(bytes / (1024 * 1024)).toFixed(1)} MB`;

/** The window of a new video: the file and the details. It hands them to the upload and closes at once. */
export function UploadDialog({ initial, onClose }: { initial?: Details; onClose: () => void }) {
  const fileId = useId();
  const { register, handleSubmit, control, formState } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { title: initial?.title ?? "", description: initial?.description ?? "" },
  });
  const chosen = useWatch({ control, name: "file" })?.item(0);

  useEffect(() => {
    const close = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", close);
    return () => document.removeEventListener("keydown", close);
  }, [onClose]);

  function send({ title, description, file }: Values) {
    const video = file.item(0);
    if (!video) return;
    startUpload(video, title, description);
    onClose();
  }

  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/50 p-4">
      {/* open, not showModal(): the backdrop and the closing are ours, and it works the same in every test and browser. */}
      <dialog
        open
        aria-modal="true"
        aria-label="Upload a video"
        className="static w-full max-w-md rounded-2xl bg-background p-6 text-foreground shadow-xl"
      >
        <h2 className="mb-4 text-xl font-semibold">Upload a video</h2>
        <form
          noValidate
          onSubmit={(event) => void (event.preventDefault(), handleSubmit(send)())}
          className="space-y-3"
        >
          <FloatingField
            label="Title"
            error={formState.errors.title?.message}
            {...register("title")}
          />
          <FloatingTextarea
            label="Description"
            error={formState.errors.description?.message}
            {...register("description")}
          />
          <div>
            <label
              htmlFor={fileId}
              className="flex cursor-pointer flex-col items-center gap-1 rounded-xl border border-dashed border-input px-4 py-8 text-center transition-colors hover:bg-muted"
            >
              {chosen ? (
                <>
                  <span className="font-medium">{chosen.name}</span>
                  <span className="text-sm text-muted-foreground">{megabytes(chosen.size)}</span>
                </>
              ) : (
                <span className="text-muted-foreground">Choose a video file</span>
              )}
            </label>
            <input
              id={fileId}
              type="file"
              accept="video/mp4,video/webm,video/quicktime"
              aria-label="Video file"
              aria-describedby={formState.errors.file ? `${fileId}-error` : undefined}
              className="sr-only"
              {...register("file")}
            />
            {formState.errors.file && (
              <p id={`${fileId}-error`} className="mt-1.5 px-1 text-sm text-destructive">
                {formState.errors.file.message}
              </p>
            )}
          </div>
          <SubmitButton>Upload</SubmitButton>
          <button
            type="button"
            onClick={onClose}
            className="w-full rounded-full border border-input py-3 text-base transition-colors hover:bg-muted"
          >
            Cancel
          </button>
        </form>
      </dialog>
    </div>
  );
}
