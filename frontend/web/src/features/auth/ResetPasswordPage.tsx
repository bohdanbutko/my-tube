import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useSearchParams } from "react-router";
import { z } from "zod";

import { AuthLayout } from "./AuthLayout";
import { FloatingField } from "./FloatingField";
import { resetPassword } from "./password-reset";
import { SubmitButton } from "./SubmitButton";

const schema = z.object({
  newPassword: z.string().min(8, "Use 8 to 128 characters.").max(128, "Use 8 to 128 characters."),
});
type Values = z.infer<typeof schema>;

const NEW_LINK = (
  <Link to="/forgot-password" className="text-primary hover:underline">
    Ask for a new link
  </Link>
);

/** The page the emailed link opens: the secret is in the address (`?token=`), and the form sets the new password. */
export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const token = params.get("token");
  const [state, setState] = useState<"asking" | "done" | "invalid-link" | "unavailable">("asking");
  const { register, handleSubmit, setError, formState } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { newPassword: "" },
  });
  const submit = handleSubmit(async ({ newPassword }) => {
    if (!token) return;
    const result = await resetPassword(token, newPassword);
    if (result === "invalid-password")
      setError("newPassword", { message: "Use 8 to 128 characters." });
    else setState(result === "invalid-link" || result === "unavailable" ? result : "done");
  });

  if (state === "done") {
    return (
      <AuthLayout title="Password changed">
        <p className="text-center">Your password is changed. You were signed out everywhere.</p>
        <p className="mt-8 text-center text-sm">
          <Link to="/login" className="text-primary hover:underline">
            Sign in
          </Link>
        </p>
      </AuthLayout>
    );
  }
  if (!token || state === "invalid-link") {
    return (
      <AuthLayout title="Reset your password">
        <p role="alert" className="text-center">
          This link is not valid or has expired.
        </p>
        <p className="mt-8 text-center text-sm">{NEW_LINK}</p>
      </AuthLayout>
    );
  }
  return (
    <AuthLayout title="Set a new password">
      <form
        noValidate
        onSubmit={(event) => void (event.preventDefault(), submit())}
        className="space-y-3"
      >
        <FloatingField
          label="New password"
          type="password"
          autoComplete="new-password"
          error={formState.errors.newPassword?.message}
          {...register("newPassword")}
        />
        {state === "unavailable" && (
          <p role="alert" className="px-1 text-sm text-destructive">
            Something went wrong. Try again in a moment.
          </p>
        )}
        <SubmitButton busy={formState.isSubmitting}>Set the password</SubmitButton>
      </form>
    </AuthLayout>
  );
}
