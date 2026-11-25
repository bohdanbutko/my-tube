import { zodResolver } from "@hookform/resolvers/zod";
import { motion } from "motion/react";
import { useId, useRef, useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { Link } from "react-router";
import { z } from "zod";

import { AuthLayout } from "@/features/auth/AuthLayout";
import { FloatingField } from "@/features/auth/FloatingField";
import { SubmitButton } from "@/features/auth/SubmitButton";

import { FloatingTextarea } from "./FloatingTextarea";
import { uploadVideo, type UploadResult } from "./upload";

const schema = z.object({
  title: z.string().trim().min(1, "Enter a title.").max(100, "Use up to 100 characters."),
  description: z.string().max(5000, "Use up to 5000 characters."),
  file: z.custom<FileList>().refine((files) => files?.length === 1, "Choose a video file."),
});
type Values = z.infer<typeof schema>;

type Phase =
  | { name: "form"; notice?: string }
  | { name: "uploading"; uploaded: number; total: number }
  | { name: "interrupted" }
  | { name: "done" };

const megabytes = (bytes: number) => `${(bytes / (1024 * 1024)).toFixed(1)} MB`;

export function UploadPage() {
  const [phase, setPhase] = useState<Phase>({ name: "form" });
  const cancel = useRef<AbortController | null>(null);
  const last = useRef<Values | null>(null);
  const fileId = useId();
  const { register, handleSubmit, control, setError, reset, formState } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { title: "", description: "" },
  });
  const chosen = useWatch({ control, name: "file" })?.item(0);

  async function send({ title, description, file }: Values) {
    const video = file.item(0);
    if (!video) return;
    const controller = new AbortController();
    cancel.current = controller;
    last.current = { title, description, file };
    setPhase({ name: "uploading", uploaded: 0, total: video.size });
    const result = await uploadVideo({
      file: video,
      title,
      description,
      signal: controller.signal,
      onProgress: (uploaded, total) => setPhase({ name: "uploading", uploaded, total }),
    });
    setPhase(next(result));
    if (!result.ok && result.reason === "invalid-input") {
      const { title: t, description: d, content_type, size } = result.fields;
      if (t) setError("title", { message: t });
      if (d) setError("description", { message: d });
      if (content_type ?? size) setError("file", { message: content_type ?? size });
    }
  }

  if (phase.name === "uploading") {
    const percent = phase.total === 0 ? 0 : Math.floor((phase.uploaded / phase.total) * 100);
    return (
      <AuthLayout title="Uploading">
        {/* A bar that fills smoothly in every browser: a native <progress> is drawn and animated differently in each. */}
        <div
          // oxlint-disable-next-line jsx-a11y/prefer-tag-over-role
          role="progressbar"
          aria-label="Upload progress"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={percent}
          className="h-2 overflow-hidden rounded-full bg-muted"
        >
          <motion.div
            className="h-full rounded-full bg-primary"
            initial={false}
            animate={{ width: `${percent}%` }}
            transition={{ duration: 0.3, ease: "easeOut" }}
          />
        </div>
        <p className="mt-3 text-center text-sm text-muted-foreground">{percent}%</p>
        <button
          type="button"
          onClick={() => cancel.current?.abort()}
          className="mt-8 w-full rounded-full border border-input py-3 text-base transition-colors hover:bg-muted"
        >
          Cancel
        </button>
      </AuthLayout>
    );
  }

  if (phase.name === "done") {
    return (
      <AuthLayout title="Done">
        <p className="text-center">Your video is uploaded.</p>
        <p className="mt-2 text-center text-sm text-muted-foreground">
          It is being processed (a minute or two, a long video takes longer): follow it in my
          videos, it shows up in the feed when it is ready.
        </p>
        <button
          type="button"
          onClick={() => {
            reset();
            setPhase({ name: "form" });
          }}
          className="mt-8 w-full rounded-full border border-input py-3 text-base transition-colors hover:bg-muted"
        >
          Upload another
        </button>
        <Link
          to="/my-videos"
          className="mt-4 block text-center text-sm text-primary hover:underline"
        >
          Go to my videos
        </Link>
      </AuthLayout>
    );
  }

  if (phase.name === "interrupted") {
    return (
      <AuthLayout title="Interrupted">
        <p role="alert" className="text-center">
          The upload was interrupted. What was sent is saved: try again to go on from there.
        </p>
        <div className="mt-8">
          <SubmitButton type="button" onClick={() => last.current && void send(last.current)}>
            Try again
          </SubmitButton>
        </div>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout title="Upload a video">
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
        {phase.notice && <p className="px-1 text-sm text-muted-foreground">{phase.notice}</p>}
        <SubmitButton busy={formState.isSubmitting}>Upload</SubmitButton>
      </form>
    </AuthLayout>
  );
}

function next(result: UploadResult): Phase {
  if (result.ok) return { name: "done" };
  if (result.reason === "interrupted") return { name: "interrupted" };
  if (result.reason === "cancelled") {
    return {
      name: "form",
      notice: "Upload cancelled. Upload again to go on from where it stopped.",
    };
  }
  return { name: "form" };
}
