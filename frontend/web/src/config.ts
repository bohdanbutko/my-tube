/** The addresses of the services; the generated API client is the only place that uses them (0019). */
function required(name: keyof ImportMetaEnv): string {
  const value = import.meta.env[name] as string | undefined;
  if (!value) {
    throw new Error(`${name} is not set: copy .env.example to .env`);
  }
  return value;
}

export const config = {
  authUrl: required("VITE_AUTH_URL"),
};
