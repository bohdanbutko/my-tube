import { motion } from "motion/react";
import type { ReactNode } from "react";

/** The centred column all the account screens share; it rises into place when the page opens. */
export function AuthLayout({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="flex min-h-svh items-center justify-center p-6">
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.4, ease: "easeOut" }}
        className="w-full max-w-sm"
      >
        <h1 className="mb-8 text-center text-3xl font-semibold tracking-tight">{title}</h1>
        {children}
      </motion.div>
    </main>
  );
}
