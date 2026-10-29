---
paths:
  - "src/features/auth/*Page.tsx"
  - "src/features/auth/Floating*.tsx"
  - "src/features/auth/SubmitButton.tsx"
  - "src/features/auth/AuthLayout.tsx"
  - "src/features/auth/guards.tsx"
  - "src/features/account/**"
  - "src/features/home/**"
  - "src/routes.tsx"
---

# The screens

- Apple-style: a floating label inside the field (`FloatingField`), a round arrow button (`ArrowButton`), `motion` for the animations, the system font stack and the system light/dark theme (`prefers-color-scheme`, no switch).
- Sign-in has two steps: the email is checked in the browser (no request: an answer about the email alone would tell which accounts exist), the password slides in by itself once the email looks like one (Enter then moves to it), hidden and `inert` before that. A refusal says once "Invalid email or password." (never which of the two), keeps the email, clears the password and focuses it.
- Sign-up shows the one rule of the password (8 to 128 characters, as the service checks) and ticks it off while the user types; there is no composition rule (decision on passwords in `architecture/security.md`).
- `src/routes.tsx` lists the routes (the tests render the same list); `RequireUser` and `RequireGuest` render nothing until auth has answered, so a reload does not bounce a signed-in user to the sign-in page.
