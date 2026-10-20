import { zodResolver } from "@hookform/resolvers/zod";
import { motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useNavigate } from "react-router";
import { z } from "zod";

import { ArrowButton } from "./ArrowButton";
import { AuthLayout } from "./AuthLayout";
import { FloatingField } from "./FloatingField";
import { logIn } from "./session";

const schema = z.object({
  email: z.email("Enter a valid email address."),
  password: z.string().min(1),
});
type Values = z.infer<typeof schema>;

const unavailable = "Something went wrong. Try again in a moment.";

/** Two steps, as on apple.com: the email first, the password appears under it when the email looks right. */
export function SignInPage() {
  const navigate = useNavigate();
  const [step, setStep] = useState<"email" | "password">("email");
  const [failure, setFailure] = useState<string>();
  const passwordInput = useRef<HTMLInputElement | null>(null);
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { email: "", password: "" },
  });
  const { register, handleSubmit, trigger, setValue, formState } = form;
  const passwordField = register("password");

  useEffect(() => {
    if (step === "password") passwordInput.current?.focus();
  }, [step]);

  async function submit() {
    if (step === "email") {
      // no request here: an answer about the email alone would tell which accounts exist
      if (await trigger("email")) setStep("password");
      return;
    }
    await handleSubmit(async ({ email, password }) => {
      setFailure(undefined);
      const result = await logIn(email, password);
      if (result.ok) return navigate("/");
      setValue("password", "");
      passwordInput.current?.focus();
      setFailure(result.reason === "unavailable" ? unavailable : "Invalid email or password.");
    })();
  }

  const open = step === "password";
  return (
    <AuthLayout title="Sign in">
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
        <motion.div
          initial={false}
          animate={{ height: open ? "auto" : 0, opacity: open ? 1 : 0 }}
          transition={{ duration: 0.3, ease: "easeOut" }}
          className="-m-1 overflow-hidden p-1"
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
          <p role="alert" className="px-1 text-sm text-destructive">
            {failure}
          </p>
        )}
        <div className="flex justify-end">
          <ArrowButton aria-label={open ? "Sign in" : "Continue"} busy={formState.isSubmitting} />
        </div>
      </form>
      <p className="mt-8 text-center text-sm text-muted-foreground">
        New here?{" "}
        <Link to="/signup" className="text-primary hover:underline">
          Create your account
        </Link>
      </p>
    </AuthLayout>
  );
}
