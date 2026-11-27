import { LoaderCircle } from "lucide-react";
import { motion } from "motion/react";

import {
  cancelUpload,
  canRetry,
  retryUpload,
  usePending,
  type Pending,
} from "@/features/upload/pending-uploads";

const button = "text-sm text-primary hover:underline";

function Progress({ percent }: { percent: number }) {
  return (
    // A bar that fills smoothly in every browser: a native <progress> is drawn and animated differently in each.
    <div
      // oxlint-disable-next-line jsx-a11y/prefer-tag-over-role
      role="progressbar"
      aria-label={`Upload progress`}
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
  );
}

/** A video that is on its way to the service: its state and its problem are on the tile itself. */
export function PendingTile({ item }: { item: Pending }) {
  const remove = usePending((state) => state.remove);
  const percent = item.total === 0 ? 0 : Math.floor((item.uploaded / item.total) * 100);
  return (
    <div className="flex flex-col gap-2">
      <div className="flex aspect-video flex-col items-center justify-center gap-3 rounded-xl bg-muted p-4">
        {item.status === "uploading" && <Progress percent={percent} />}
        {item.status === "sent" && <LoaderCircle className="size-8 animate-spin" aria-hidden />}
      </div>
      <span className="font-medium">{item.title}</span>
      {item.status === "uploading" && (
        <>
          <span className="text-sm text-muted-foreground">Uploading {percent}%</span>
          <button type="button" onClick={() => cancelUpload(item.id)} className={button}>
            Cancel
          </button>
        </>
      )}
      {item.status === "sent" && <span className="text-sm text-muted-foreground">Processing</span>}
      {item.status === "interrupted" && (
        <>
          <span role="alert" className="text-sm text-muted-foreground">
            The upload was interrupted. What was sent is saved.
            {!canRetry(item.id) && " Choose the same file again with the plus to go on."}
          </span>
          <div className="flex gap-4">
            {canRetry(item.id) && (
              <button type="button" onClick={() => retryUpload(item.id)} className={button}>
                Try again
              </button>
            )}
            <button type="button" onClick={() => remove(item.id)} className={button}>
              Remove
            </button>
          </div>
        </>
      )}
      {item.status === "refused" && (
        <>
          <span role="alert" className="text-sm text-destructive">
            {item.message}
          </span>
          <button type="button" onClick={() => remove(item.id)} className={button}>
            Remove
          </button>
        </>
      )}
    </div>
  );
}
