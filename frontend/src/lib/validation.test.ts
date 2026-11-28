import { describe, expect, it } from "vitest";
import { emailError, passwordError } from "./validation";
import { isOverdue } from "./utils";

describe("passwordError", () => {
  it("rejects short, letters-only and digits-only passwords", () => {
    expect(passwordError("abc1")).toBeDefined();
    expect(passwordError("abcdefgh")).toBeDefined();
    expect(passwordError("12345678")).toBeDefined();
  });
  it("accepts letters + numbers", () => expect(passwordError("Password123")).toBeUndefined());
});

describe("emailError", () => {
  it("validates shape", () => {
    expect(emailError("nope")).toBeDefined();
    expect(emailError("a@b.co")).toBeUndefined();
  });
});

describe("isOverdue", () => {
  it("is false for done tasks and missing dates", () => {
    expect(isOverdue("2000-01-01", "done")).toBe(false);
    expect(isOverdue(null)).toBe(false);
  });
  it("is true for past dates", () => expect(isOverdue("2000-01-01", "todo")).toBe(true));
  it("is false for far-future dates", () => expect(isOverdue("2999-01-01", "todo")).toBe(false));
});
