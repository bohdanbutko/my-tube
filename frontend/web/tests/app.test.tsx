import { render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import App from "@/App";
import { config } from "@/config";

import { server } from "./mocks/server";

describe("App", () => {
  it("shows the name of the application", () => {
    server.use(
      http.post(`${config.authUrl}/refresh`, () => HttpResponse.json({}, { status: 401 })),
    );
    render(<App />);

    expect(screen.getByRole("heading", { name: /my-tube/i })).toBeInTheDocument();
  });
});
