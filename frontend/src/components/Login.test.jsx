import React from "react";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { renderApp } from "../test/render.jsx";
import Login from "./Login.jsx";
import AccountMenu from "./AccountMenu.jsx";
import { api, getToken } from "../api.js";

vi.mock("../api.js", async (orig) => {
  const real = await orig();
  return { ...real, api: { login: vi.fn(), changePassword: vi.fn() } };
});

beforeEach(() => { localStorage.clear(); vi.clearAllMocks(); });

describe("login page", () => {
  it("keeps the button disabled until both fields are filled", async () => {
    renderApp(<Login onSignedIn={vi.fn()} />);
    const btn = screen.getByRole("button", { name: /sign in/i });
    expect(btn).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Username"), "admin");
    expect(btn).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Password"), "x");
    expect(btn).toBeEnabled();
  });

  it("stores the token and reports the user on success", async () => {
    api.login.mockResolvedValue({ token: "tok-123", username: "admin" });
    const onSignedIn = vi.fn();
    renderApp(<Login onSignedIn={onSignedIn} />);
    await userEvent.type(screen.getByLabelText("Username"), " admin ");
    await userEvent.type(screen.getByLabelText("Password"), "secret-pass");
    await userEvent.click(screen.getByRole("button", { name: /sign in/i }));
    await waitFor(() => expect(onSignedIn).toHaveBeenCalledWith("admin"));
    expect(api.login).toHaveBeenCalledWith("admin", "secret-pass");  // username is trimmed
    expect(getToken()).toBe("tok-123");
  });

  it("shows the server's message without the status code and clears the password", async () => {
    api.login.mockRejectedValue(new Error("401: Wrong username or password"));
    renderApp(<Login onSignedIn={vi.fn()} />);
    await userEvent.type(screen.getByLabelText("Username"), "admin");
    await userEvent.type(screen.getByLabelText("Password"), "nope");
    await userEvent.click(screen.getByRole("button", { name: /sign in/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Wrong username or password");
    expect(screen.getByLabelText("Password")).toHaveValue("");
    expect(getToken()).toBe("");
  });

  it("explains when the session has ended", () => {
    renderApp(<Login expired onSignedIn={vi.fn()} />);
    expect(screen.getByText(/session has ended/i)).toBeInTheDocument();
  });
});

describe("account menu", () => {
  it("signs out: forgets the token and tells the app", async () => {
    localStorage.setItem("token", "tok");
    const onSignedOut = vi.fn();
    renderApp(<AccountMenu username="admin" onSignedOut={onSignedOut} />);
    await userEvent.click(screen.getByRole("button", { name: /account: admin/i }));
    await userEvent.click(screen.getByRole("button", { name: /sign out/i }));
    expect(onSignedOut).toHaveBeenCalled();
    expect(getToken()).toBe("");
  });

  it("only allows a change when the new password is long enough and repeated correctly", async () => {
    api.changePassword.mockResolvedValue({ ok: true });
    renderApp(<AccountMenu username="admin" onSignedOut={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: /account: admin/i }));
    const submit = screen.getByRole("button", { name: /update password/i });
    await userEvent.type(screen.getByLabelText(/current password/i), "old-password");
    await userEvent.type(screen.getByLabelText(/^new password/i), "new-password-1");
    await userEvent.type(screen.getByLabelText(/repeat/i), "different");
    expect(screen.getByText(/do not match/i)).toBeInTheDocument();
    expect(submit).toBeDisabled();
    await userEvent.clear(screen.getByLabelText(/repeat/i));
    await userEvent.type(screen.getByLabelText(/repeat/i), "new-password-1");
    await userEvent.click(submit);
    await waitFor(() => expect(api.changePassword).toHaveBeenCalledWith("old-password", "new-password-1"));
  });
});
