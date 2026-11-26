import { zodResolver } from "@hookform/resolvers/zod";
import { Check, Circle } from "lucide-react";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { Link, useNavigate } from "react-router";
import { z } from "zod";

import { AuthLayout } from "./AuthLayout";
import { FloatingField } from "./FloatingField";
import { signUp } from "./session";
import { SubmitButton } from "./SubmitButton";

const schema = z.object({
  email: z.email("Enter a valid email address."),
  password: z.string().min(8, "Use 8 to 128 characters.").max(128, "Use 8 to 128 characters."),
});
type Values = z.infer<typeof schema>;

export function SignUpPage() {
  const navigate = useNavigate();
  const [failure, setFailure] = useState<string>();
  const { register, handleSubmit, control, setError, formState } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { email: "", password: "" },
  });
  const longEnough = schema.shape.password.safeParse(
    useWatch({ control, name: "password" }),
  ).success;

  const submit = handleSubmit(async ({ email, password }) => {
    setFailure(undefined);
    const result = await signUp(email, password);
    if (result.ok) return navigate("/");
    if (result.reason === "email-taken") {
      setError("email", { message: "An account with this email already exists." });
    } else if (result.reason === "invalid-input") {
      const { email: emailProblem, password: passwordProblem } = result.fields;
      if (emailProblem) setError("email", { message: emailProblem });
      if (passwordProblem) setError("password", { message: passwordProblem });
    } else if (result.reason === "too-many-attempts") {
      setFailure("Too many attempts. Try again in a few minutes.");
    } else {
      setFailure("Something went wrong. Try again in a moment.");
    }
  });

  return (
    <AuthLayout title="Create your account">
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
        <FloatingField
          label="Password"
          type="password"
          autoComplete="new-password"
          error={formState.errors.password?.message}
          {...register("password")}
        />
        <ul className="px-1 text-sm">
          <li
            aria-label="At least 8 characters"
            className={longEnough ? "text-foreground" : "text-muted-foreground"}
          >
            <span className="flex items-center gap-2">
              {longEnough ? <Check className="size-4" /> : <Circle className="size-4" />}
              At least 8 characters
              <span className="sr-only">{longEnough ? "Met" : "Not met"}</span>
            </span>
          </li>
        </ul>
        {failure && (
          <p role="alert" className="px-1 text-sm text-destructive">
            {failure}
          </p>
        )}
        <SubmitButton busy={formState.isSubmitting}>Create account</SubmitButton>
      </form>
      <p className="mt-8 text-center text-sm text-muted-foreground">
        Already have an account?{" "}
        <Link to="/login" className="text-primary hover:underline">
          Sign in
        </Link>
      </p>
    </AuthLayout>
  );
}
