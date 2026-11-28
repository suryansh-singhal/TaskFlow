import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { useAuthStore } from "@/store/auth";
import { LoginPage, RegisterPage } from "./auth";

vi.mock("sonner", () => ({ toast: { error: vi.fn(), success: vi.fn(), info: vi.fn() } }));

const renderPage = (ui: React.ReactElement) =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { mutations: { retry: false } } })}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );

describe("auth pages", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useAuthStore.getState().logoutLocal();
  });

  it("login blocks submission with an invalid email", async () => {
    const post = vi.spyOn(api, "post");
    renderPage(<LoginPage />);
    await userEvent.type(screen.getByLabelText("Email"), "not-an-email");
    await userEvent.type(screen.getByLabelText(/^Password/), "whatever1");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Enter a valid email address")).toBeInTheDocument();
    expect(post).not.toHaveBeenCalled();
  });

  it("login stores tokens on success", async () => {
    vi.spyOn(api, "post").mockResolvedValue({ data: { access_token: "A", refresh_token: "R", token_type: "bearer" } });
    renderPage(<LoginPage />);
    await userEvent.type(screen.getByLabelText("Email"), "alice@taskflow.dev");
    await userEvent.type(screen.getByLabelText(/^Password/), "Password123!");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(useAuthStore.getState().accessToken).toBe("A"));
    expect(useAuthStore.getState().refreshToken).toBe("R");
  });

  it("register shows password rules and does not call the API when invalid", async () => {
    const post = vi.spyOn(api, "post");
    renderPage(<RegisterPage />);
    await userEvent.type(screen.getByLabelText("Full name"), "Test User");
    await userEvent.type(screen.getByLabelText("Email"), "t@example.com");
    await userEvent.type(screen.getByLabelText(/^Password/), "short");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/at least 8 characters/i);
    expect(post).not.toHaveBeenCalled();
  });
});
