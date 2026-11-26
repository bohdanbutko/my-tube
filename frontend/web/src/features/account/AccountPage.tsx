import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { AuthLayout } from "@/features/auth/AuthLayout";
import { FloatingField } from "@/features/auth/FloatingField";
import { logOut } from "@/features/auth/session";
import { useSession } from "@/features/auth/session-store";
import { SubmitButton } from "@/features/auth/SubmitButton";
import { userIdOf } from "@/features/auth/user-id";
import { ProfileForm } from "@/features/profile/ProfileForm";
import { useProfile } from "@/features/profile/use-profile";

import { changeEmail, changePassword } from "./change";

const LENGTH = "Use 8 to 128 characters.";
const emailSchema = z.object({
  newEmail: z.email("Enter a valid email address."),
  password: z.string().min(1, "Enter your password."),
});
const passwordSchema = z.object({
  currentPassword: z.string().min(1, "Enter your current password."),
  newPassword: z.string().min(8, LENGTH).max(128, LENGTH),
});

function EmailForm() {
  const [done, setDone] = useState<string>();
  const [failure, setFailure] = useState<string>();
  const { register, handleSubmit, setError, reset, formState } = useForm({
    resolver: zodResolver(emailSchema),
    defaultValues: { newEmail: "", password: "" },
  });
  const submit = handleSubmit(async ({ newEmail, password }) => {
    setDone(undefined);
    setFailure(undefined);
    const result = await changeEmail(password, newEmail);
    if (result.ok) {
      setDone(newEmail);
      return reset();
    }
    if (result.reason === "wrong-password")
      setError("password", { message: "The password is wrong." });
    else if (result.reason === "email-taken")
      setError("newEmail", { message: "An account with this email already exists." });
    else if (result.reason === "invalid-input")
      setError("newEmail", { message: result.fields.new_email ?? "Enter a valid email address." });
    else setFailure("Something went wrong. Try again in a moment.");
  });

  return (
    <form
      noValidate
      onSubmit={(event) => void (event.preventDefault(), submit())}
      className="space-y-3"
    >
      <h2 className="text-lg font-medium">Email</h2>
      <FloatingField
        label="New email"
        type="email"
        autoComplete="off"
        error={formState.errors.newEmail?.message}
        {...register("newEmail")}
      />
      <FloatingField
        label="Password"
        type="password"
        autoComplete="current-password"
        error={formState.errors.password?.message}
        {...register("password")}
      />
      {done && (
        <output className="block px-1 text-sm">Your email is now {done}. Use it to sign in.</output>
      )}
      {failure && (
        <p role="alert" className="px-1 text-sm text-destructive">
          {failure}
        </p>
      )}
      <SubmitButton busy={formState.isSubmitting}>Change email</SubmitButton>
    </form>
  );
}

function PasswordForm() {
  const [failure, setFailure] = useState<string>();
  const { register, handleSubmit, setError, formState } = useForm({
    resolver: zodResolver(passwordSchema),
    defaultValues: { currentPassword: "", newPassword: "" },
  });
  const submit = handleSubmit(async ({ currentPassword, newPassword }) => {
    setFailure(undefined);
    const result = await changePassword(currentPassword, newPassword);
    // Auth ended every session, this one too: the user signs in again with the new password.
    if (result.ok) return logOut();
    if (result.reason === "wrong-password")
      setError("currentPassword", { message: "The current password is wrong." });
    else if (result.reason === "invalid-input") setError("newPassword", { message: LENGTH });
    else setFailure("Something went wrong. Try again in a moment.");
  });

  return (
    <form
      noValidate
      onSubmit={(event) => void (event.preventDefault(), submit())}
      className="space-y-3"
    >
      <h2 className="text-lg font-medium">Password</h2>
      <FloatingField
        label="Current password"
        type="password"
        autoComplete="current-password"
        error={formState.errors.currentPassword?.message}
        {...register("currentPassword")}
      />
      <FloatingField
        label="New password"
        type="password"
        autoComplete="new-password"
        error={formState.errors.newPassword?.message}
        {...register("newPassword")}
      />
      <p className="px-1 text-sm text-muted-foreground">
        You will be signed out on every device, and sign in again with the new password.
      </p>
      {failure && (
        <p role="alert" className="px-1 text-sm text-destructive">
          {failure}
        </p>
      )}
      <SubmitButton busy={formState.isSubmitting}>Change password</SubmitButton>
    </form>
  );
}

function ProfileSection() {
  const user = useSession((state) => userIdOf(state.accessToken));
  const profile = useProfile(user);
  if (!user || profile.isPending) return null;
  // A profile that is not made yet (the event of the sign-up is a moment behind) is made by the first save.
  const current = profile.data ?? { user_id: user, display_name: "", bio: "", avatar: null };
  return <ProfileForm key={profile.data ? "made" : "not-yet"} profile={current} />;
}

export function AccountPage() {
  return (
    <AuthLayout title="Account">
      <div className="space-y-10">
        <ProfileSection />
        <EmailForm />
        <PasswordForm />
        <button
          type="button"
          onClick={() => void logOut()}
          className="w-full rounded-xl border border-input py-3 text-base transition-colors hover:bg-muted"
        >
          Sign out
        </button>
      </div>
    </AuthLayout>
  );
}
