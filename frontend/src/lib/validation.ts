/** Client-side mirrors of the backend rules (the server remains the source of truth). */
export function passwordError(pw: string): string | undefined {
  if (pw.length < 8) return "Password must be at least 8 characters";
  if (!/[A-Za-z]/.test(pw) || !/\d/.test(pw)) return "Password must contain letters and numbers";
  return undefined;
}
export const emailError = (e: string): string | undefined =>
  /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(e) ? undefined : "Enter a valid email address";
