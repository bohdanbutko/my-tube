import { describe, expect, it } from "vitest";

import { userIdOf } from "@/features/auth/user-id";

import { tokenOf } from "../mocks/catalog";

describe("the user of an access token", () => {
  it("is the subject of the token", () => {
    expect(userIdOf(tokenOf("0191a0de-0000-7000-8000-0000000000aa"))).toBe(
      "0191a0de-0000-7000-8000-0000000000aa",
    );
  });

  it.each([null, "", "garbage", "a.b.c", "a..c"])("is nobody for %j", (token) => {
    expect(userIdOf(token)).toBeNull();
  });
});
