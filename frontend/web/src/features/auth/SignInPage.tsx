import { zodResolver } from "@hookform/resolvers/zod";
import { motion } from "motion/react";
import { useRef, useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { Link, useNavigate } from "react-router";
import { z } from "zod";

import { AuthLayout } from "./AuthLayout";
import { FloatingField } from "./FloatingField";
import { logIn } from "./session";
import { SubmitButton } from "./SubmitButton";

const schema = z.object({
  email: z.email("Enter a valid email address."),
  password: z.string().min(1),
});
type Values = z.infer<typeof schema>;

const unavailable = "Something went wrong. Try again in a moment.";
const tooManyAttempts = "Too many attempts. Try again in a few minutes.";

/** Two steps, as on apple.com: the email first, the password slides in under it once the email looks right. */
export function SignInPage() {
  const navigate = useNavigate();
  const [failure, setFailure] = useState<string>();
  const passwordInput = useRef<HTMLInputElement | null>(null);
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { email: "", password: "" },
  });
  const { register, handleSubmit, trigger, setValue, getValues, control, formState } = form;
  // the password appears as soon as what the user typed looks like an email
  const open = schema.shape.email.safeParse(useWatch({ control, name: "email" })).success;
  const passwordField = register("password");

  async function submit() {
    if (!open) {
      await trigger("email"); // shows what is wrong with the email; no request, see above
      return;
    }
    if (!getValues("password")) {
      passwordInput.current?.focus(); // Enter in the email field moves on to the password
      return;
    }
    await handleSubmit(async ({ email, password }) => {
      setFailure(undefined);
      const result = await logIn(email, password);
      if (result.ok) return navigate("/");
      setValue("password", "");
      passwordInput.current?.focus();
      setFailure(
        result.reason === "unavailable"
          ? unavailable
          : result.reason === "too-many-attempts"
            ? tooManyAttempts
            : "Invalid email or password.",
      );
    })();
  }

  return (
    <AuthLayout title="Sign in">
      <form
        noValidate
        onSubmit={(event) => void (event.preventDefault(), submit())}
        className="flex flex-col"
      >
        <FloatingField
          label="Email"
          type="email"
          autoComplete="username"
          error={formState.errors.email?.message}
          {...register("email")}
        />
        <motion.div
          initial={false}
          animate={{ height: open ? "auto" : 0, opacity: open ? 1 : 0 }}
          transition={{ duration: 0.3, ease: "easeOut" }}
          className="-mx-1 -mb-1 overflow-hidden px-1 pt-3 pb-1"
          inert={!open}
        >
          <FloatingField
            label="Password"
            type="password"
            autoComplete="current-password"
            {...passwordField}
            ref={(element) => {
              passwordField.ref(element);
              passwordInput.current = element;
            }}
          />
        </motion.div>
        {failure && (
          <p role="alert" className="mt-3 px-1 text-sm text-destructive">
            {failure}
          </p>
        )}
        <SubmitButton className="mt-3" busy={formState.isSubmitting}>
          {open ? "Sign in" : "Continue"}
        </SubmitButton>
      </form>
      <p className="mt-6 text-center text-sm">
        <Link to="/forgot-password" className="text-primary hover:underline">
          Forgot password?
        </Link>
      </p>
      <p className="mt-4 text-center text-sm text-muted-foreground">
        New here?{" "}
        <Link to="/signup" className="text-primary hover:underline">
          Create your account
        </Link>
      </p>
    </AuthLayout>
  );
}
