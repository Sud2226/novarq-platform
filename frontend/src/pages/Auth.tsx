import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AuthShell } from "../components/Layout";
import { Button, ErrorBox, Field, Input } from "../components/ui";
import { useAuth } from "../lib/auth";

export function LoginPage() {
  const { login } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await login(email, password);
      nav("/");
    } catch (x) {
      setErr(x);
    } finally {
      setBusy(false);
    }
  };
  return (
    <AuthShell>
      <h2 className="text-2xl font-semibold tracking-tight text-navy-900">Sign in</h2>
      <p className="mt-1 text-sm text-slate-500">Welcome back to NOVARQ INSIGHT.</p>
      <form onSubmit={submit} className="mt-6 space-y-4">
        {!!err && <ErrorBox error={err} />}
        <Field label="Work email">
          <Input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label="Password">
          <Input type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <Button type="submit" loading={busy} className="w-full">
          Sign in
        </Button>
      </form>
      <p className="mt-6 text-center text-sm text-slate-500">
        New to NOVARQ?{" "}
        <Link to="/register" className="font-medium text-brand-600 hover:underline">
          Create an organisation
        </Link>
      </p>
    </AuthShell>
  );
}

export function RegisterPage() {
  const { register } = useAuth();
  const nav = useNavigate();
  const [f, setF] = useState({ organization_name: "", full_name: "", email: "", password: "" });
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await register(f);
      nav("/");
    } catch (x) {
      setErr(x);
    } finally {
      setBusy(false);
    }
  };
  return (
    <AuthShell>
      <h2 className="text-2xl font-semibold tracking-tight text-navy-900">Create your organisation</h2>
      <p className="mt-1 text-sm text-slate-500">You'll be the owner and can invite your team later.</p>
      <form onSubmit={submit} className="mt-6 space-y-4">
        {!!err && <ErrorBox error={err} />}
        <Field label="Organisation name">
          <Input required minLength={2} value={f.organization_name} onChange={set("organization_name")} placeholder="Acme Industries Pvt Ltd" />
        </Field>
        <Field label="Your name">
          <Input required value={f.full_name} onChange={set("full_name")} />
        </Field>
        <Field label="Work email">
          <Input type="email" required value={f.email} onChange={set("email")} />
        </Field>
        <Field label="Password" hint="At least 8 characters">
          <Input type="password" required minLength={8} value={f.password} onChange={set("password")} autoComplete="new-password" />
        </Field>
        <Button type="submit" loading={busy} className="w-full">
          Create organisation
        </Button>
      </form>
      <p className="mt-6 text-center text-sm text-slate-500">
        Already have an account?{" "}
        <Link to="/login" className="font-medium text-brand-600 hover:underline">
          Sign in
        </Link>
      </p>
    </AuthShell>
  );
}
