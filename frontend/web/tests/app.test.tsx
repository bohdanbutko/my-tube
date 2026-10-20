import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import App from "@/App";

describe("App", () => {
  it("shows the name of the application", () => {
    render(<App />);

    expect(
      screen.getByRole("heading", { name: /my-tube/i }),
    ).toBeInTheDocument();
  });
});
