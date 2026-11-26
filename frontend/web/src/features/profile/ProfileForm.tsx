import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { FloatingField } from "@/features/auth/FloatingField";
import { SubmitButton } from "@/features/auth/SubmitButton";
import { FloatingTextarea } from "@/features/upload/FloatingTextarea";

import { Avatar } from "./Avatar";
import { type Profile, saveProfile } from "./profile";
import { AVATAR_TYPES, uploadAvatar } from "./upload-avatar";

const schema = z.object({
  displayName: z
    .string()
    .trim()
    .min(1, "A name has 1 to 50 characters.")
    .max(50, "A name has 1 to 50 characters."),
  bio: z.string().max(500, "A bio has up to 500 characters."),
});

const REFUSED = "Choose a JPEG, PNG or WebP picture of up to 2 MB.";

function AvatarPicker({ profile, onSet }: { profile: Profile; onSet: () => void }) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ text: string; failed: boolean }>();

  async function choose(file: File | undefined) {
    if (!file) return;
    setBusy(true);
    setMessage(undefined);
    const result = await uploadAvatar(file);
    setBusy(false);
    if (result === "set") {
      setMessage({ text: "Picture updated.", failed: false });
      return onSet();
    }
    setMessage({
      text:
        result === "not-allowed" ? REFUSED : "The picture was not saved. Try again in a moment.",
      failed: true,
    });
  }

  return (
    <div className="flex items-center gap-4">
      <Avatar profile={profile} className="size-16 text-2xl" />
      <div className="space-y-1">
        <label className="inline-block cursor-pointer rounded-full border border-input px-4 py-1.5 text-sm transition-colors hover:bg-muted has-[:disabled]:opacity-60">
          Change picture
          <input
            type="file"
            accept={AVATAR_TYPES.join(",")}
            disabled={busy}
            className="sr-only"
            onChange={(event) => {
              void choose(event.target.files?.[0]);
              event.target.value = ""; // the same file may be chosen again
            }}
          />
        </label>
        {message &&
          (message.failed ? (
            <p role="alert" className="text-sm text-destructive">
              {message.text}
            </p>
          ) : (
            <output className="block text-sm">{message.text}</output>
          ))}
      </div>
    </div>
  );
}

/** The name, the bio, and the avatar of the signed-in user; `profile` is what the service has now. */
export function ProfileForm({ profile }: { profile: Profile }) {
  const queryClient = useQueryClient();
  const [done, setDone] = useState(false);
  const [failure, setFailure] = useState<string>();
  const { register, handleSubmit, setError, formState } = useForm({
    resolver: zodResolver(schema),
    defaultValues: { displayName: profile.display_name, bio: profile.bio },
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["profile", profile.user_id] });

  const submit = handleSubmit(async ({ displayName, bio }) => {
    setDone(false);
    setFailure(undefined);
    const result = await saveProfile(displayName, bio);
    if (result === "saved") {
      setDone(true);
      return refresh();
    }
    if (result === "invalid")
      setError("displayName", { message: "A name has 1 to 50 characters." });
    else setFailure("Something went wrong. Try again in a moment.");
  });

  return (
    <form
      noValidate
      onSubmit={(event) => void (event.preventDefault(), submit())}
      className="space-y-3"
    >
      <h2 className="text-lg font-medium">Profile</h2>
      <AvatarPicker profile={profile} onSet={() => void refresh()} />
      <FloatingField
        label="Name"
        autoComplete="nickname"
        error={formState.errors.displayName?.message}
        {...register("displayName")}
      />
      <FloatingTextarea
        label="About you"
        error={formState.errors.bio?.message}
        {...register("bio")}
      />
      {done && <output className="block px-1 text-sm">Profile saved.</output>}
      {failure && (
        <p role="alert" className="px-1 text-sm text-destructive">
          {failure}
        </p>
      )}
      <SubmitButton busy={formState.isSubmitting}>Save profile</SubmitButton>
    </form>
  );
}
