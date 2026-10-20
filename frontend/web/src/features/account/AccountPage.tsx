import { AuthLayout } from "@/features/auth/AuthLayout";
import { logOut } from "@/features/auth/session";

export function AccountPage() {
  return (
    <AuthLayout title="Account">
      <button
        type="button"
        onClick={() => void logOut()}
        className="w-full rounded-xl border border-input py-3 text-base transition-colors hover:bg-muted"
      >
        Sign out
      </button>
    </AuthLayout>
  );
}
