import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";
import { Card } from "@/components/ui/misc";
import { api, errorMessage } from "@/lib/api";
import { emailError, passwordError } from "@/lib/validation";
import { useAuthStore } from "@/store/auth";
import type { TokenPair } from "@/lib/types";

function AuthLayout({ title, subtitle, children, footer }: { title: string; subtitle: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-muted/40 p-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center justify-center gap-2">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary font-bold text-primary-foreground">T</div>
          <span className="text-xl font-semibold tracking-tight">TaskFlow</span>
        </div>
        <Card className="p-6">
          <h1 className="text-xl font-semibold">{title}</h1>
          <p className="mb-5 mt-1 text-sm text-muted-foreground">{subtitle}</p>
          {children}
        </Card>
        {footer && <p className="mt-4 text-center text-sm text-muted-foreground">{footer}</p>}
      </div>
    </div>
  );
}

function useAuthSuccess() {
  const setTokens = useAuthStore((s) => s.setTokens);
  const qc = useQueryClient();
  const nav = useNavigate();
  const loc = useLocation();
  return (t: TokenPair) => {
    qc.clear();
    setTokens(t.access_token, t.refresh_token);
    nav((loc.state as { from?: string } | null)?.from ?? "/", { replace: true });
  };
}

export function LoginPage() {
  const onSuccess = useAuthSuccess();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [touched, setTouched] = useState(false);
  const m = useMutation({
    mutationFn: () => api.post<TokenPair>("/auth/login", { email: email.trim(), password }).then((r) => r.data),
    onSuccess,
    onError: (e) => toast.error(errorMessage(e, "Login failed")),
  });
  const eErr = touched ? emailError(email) : undefined;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setTouched(true);
    if (!emailError(email) && password) m.mutate();
  };
  return (
    <AuthLayout
      title="Welcome back" subtitle="Sign in to your workspace"
      footer={<>New to TaskFlow? <Link className="text-primary hover:underline" to="/register">Create an account</Link></>}
    >
      <form onSubmit={submit} className="space-y-4" noValidate>
        <Field label="Email" error={eErr}><Input type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="alice@taskflow.dev" /></Field>
        <Field label="Password" error={touched && !password ? "Password is required" : undefined}>
          <Input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <div className="text-right"><Link className="text-xs text-primary hover:underline" to="/forgot-password">Forgot password?</Link></div>
        <Button type="submit" className="w-full" disabled={m.isPending}>{m.isPending ? "Signing in…" : "Sign in"}</Button>
      </form>
    </AuthLayout>
  );
}

export function RegisterPage() {
  const onSuccess = useAuthSuccess();
  const [f, setF] = useState({ full_name: "", email: "", password: "" });
  const [touched, setTouched] = useState(false);
  const m = useMutation({
    mutationFn: () => api.post<TokenPair>("/auth/register", { ...f, email: f.email.trim(), full_name: f.full_name.trim() }).then((r) => r.data),
    onSuccess,
    onError: (e) => toast.error(errorMessage(e, "Registration failed")),
  });
  const errs = {
    name: !f.full_name.trim() ? "Name is required" : undefined,
    email: emailError(f.email),
    password: passwordError(f.password),
  };
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });
  return (
    <AuthLayout
      title="Create your account" subtitle="Start organising work in minutes"
      footer={<>Already have an account? <Link className="text-primary hover:underline" to="/login">Sign in</Link></>}
    >
      <form
        noValidate className="space-y-4"
        onSubmit={(e) => { e.preventDefault(); setTouched(true); if (!errs.name && !errs.email && !errs.password) m.mutate(); }}
      >
        <Field label="Full name" error={touched ? errs.name : undefined}><Input autoComplete="name" value={f.full_name} onChange={set("full_name")} /></Field>
        <Field label="Email" error={touched ? errs.email : undefined}><Input type="email" autoComplete="email" value={f.email} onChange={set("email")} /></Field>
        <Field label="Password" hint="8+ characters with letters and numbers" error={touched ? errs.password : undefined}>
          <Input type="password" autoComplete="new-password" value={f.password} onChange={set("password")} />
        </Field>
        <Button type="submit" className="w-full" disabled={m.isPending}>{m.isPending ? "Creating…" : "Create account"}</Button>
      </form>
    </AuthLayout>
  );
}

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const m = useMutation({
    mutationFn: () => api.post("/auth/forgot-password", { email: email.trim() }),
    onSuccess: () => setSent(true),
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <AuthLayout title="Reset your password" subtitle="We'll email you a reset link" footer={<Link className="text-primary hover:underline" to="/login">Back to sign in</Link>}>
      {sent ? (
        <div className="space-y-3 text-sm">
          <p>If an account exists for <b>{email}</b>, a reset link is on its way.</p>
          {import.meta.env.DEV && (
            <p className="rounded-md bg-muted p-3 text-xs text-muted-foreground">
              Development mode: emails are not sent. Open the link from the{" "}
              <a className="text-primary underline" href="/api/v1/dev/outbox" target="_blank" rel="noreferrer">dev outbox</a>.
            </p>
          )}
        </div>
      ) : (
        <form noValidate className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (!emailError(email)) m.mutate(); }}>
          <Field label="Email" error={email ? emailError(email) : undefined}><Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
          <Button type="submit" className="w-full" disabled={m.isPending || !!emailError(email)}>Send reset link</Button>
        </form>
      )}
    </AuthLayout>
  );
}

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const nav = useNavigate();
  const token = params.get("token") ?? "";
  const [pw, setPw] = useState("");
  const m = useMutation({
    mutationFn: () => api.post("/auth/reset-password", { token, new_password: pw }),
    onSuccess: () => { toast.success("Password updated — please sign in"); nav("/login"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const err = pw ? passwordError(pw) : undefined;
  return (
    <AuthLayout title="Choose a new password" subtitle="Pick something you haven't used before">
      {!token ? <p className="text-sm text-destructive">This reset link is missing its token.</p> : (
        <form noValidate className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (!passwordError(pw)) m.mutate(); }}>
          <Field label="New password" error={err}><Input type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
          <Button type="submit" className="w-full" disabled={m.isPending || !!passwordError(pw)}>Update password</Button>
        </form>
      )}
    </AuthLayout>
  );
}
