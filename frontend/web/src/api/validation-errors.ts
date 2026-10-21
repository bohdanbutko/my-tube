/**
 * The 422 of the services names the field in `loc` (["body", "email"]) and says what is wrong in `msg`: the messages of
 * the fields we know, by field name. Every service answers in this one shape, so this is shared.
 */
export function fieldErrors<Field extends string>(
  error: unknown,
  fields: readonly Field[],
): Partial<Record<Field, string>> {
  const { detail } = (error ?? {}) as { detail?: { loc: (string | number)[]; msg: string }[] };
  const messages: Partial<Record<Field, string>> = {};
  for (const problem of Array.isArray(detail) ? detail : []) {
    const name = problem.loc[1];
    const known = fields.find((field) => field === name);
    if (known) messages[known] ??= problem.msg;
  }
  return messages;
}
