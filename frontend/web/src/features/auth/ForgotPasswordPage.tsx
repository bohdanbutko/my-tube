import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link } from "react-router";
import { z } from "zod";

import { AuthLayout } from "./AuthLayout";
import { FloatingField } from "./FloatingField";
import { requestPasswordReset } from "./password-reset";
import { SubmitButton } from "./SubmitButton";

const schema = z.object({ email: z.email("Enter a valid email address.") });
type Values = z.infer<typeof schema>;

export function ForgotPasswordPage() {
  const [state, setState] = useState<"asking" | "sent" | "unavailable">("asking");
  const { register, handleSubmit, formState } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { email: "" },
  });
  const submit = handleSubmit(async ({ email }) => {
    setState(await requestPasswordReset(email));
  });

  return (
    <AuthLayout title="Reset your password">
      {state === "sent" ? (
        <p className="text-center">
          If this email is registered, a link to set a new password is on its way. It works once,
          for a short time.
        </p>
      ) : (
        <form
          noValidate
          onSubmit={(event) => void (event.preventDefault(), submit())}
          className="space-y-3"
        >
          <FloatingField
            label="Email"
            type="email"
            autoComplete="username"
            error={formState.errors.email?.message}
            {...register("email")}
          />
          {state === "unavailable" && (
            <p role="alert" className="px-1 text-sm text-destructive">
              Something went wrong. Try again in a moment.
            </p>
          )}
          <SubmitButton busy={formState.isSubmitting}>Send the link</SubmitButton>
        </form>
      )}
      <p className="mt-8 text-center text-sm text-muted-foreground">
        <Link to="/login" className="text-primary hover:underline">
          Back to sign in
        </Link>
      </p>
    </AuthLayout>
  );
}
