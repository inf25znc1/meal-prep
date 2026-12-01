import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { uk } from "@/i18n/uk";
import { HelloPage } from "./HelloPage";

describe("HelloPage", () => {
  it("renders the greeting and engine status", () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <HelloPage />
      </QueryClientProvider>,
    );
    expect(screen.getByRole("heading", { name: uk.hello.title })).toBeInTheDocument();
    expect(screen.getByText(uk.hello.engineOk(453))).toBeInTheDocument();
  });
});
