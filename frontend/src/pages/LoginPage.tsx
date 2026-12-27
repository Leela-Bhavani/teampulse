import { useState } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { ArrowRight, KeyRound, Mail, TriangleAlert } from 'lucide-react';
import { Button, Field, Input } from '@/components/ui';
import { useAuth } from '@/context/AuthContext';
import { ApiError } from '@/services/api';

const DEMO_ACCOUNTS = [
  { label: 'Administrator', email: 'admin@teampulse.dev', password: 'Admin@12345' },
  { label: 'Project Manager', email: 'priya.nair@teampulse.dev', password: 'Password@123' },
  { label: 'Team Leader', email: 'rohit.verma@teampulse.dev', password: 'Password@123' },
  { label: 'Developer', email: 'sara.khan@teampulse.dev', password: 'Password@123' },
];

export default function LoginPage() {
  const { login, user } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState('priya.nair@teampulse.dev');
  const [password, setPassword] = useState('Password@123');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  if (user) {
    return <Navigate to="/dashboard" replace />;
  }

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await login(email.trim(), password);
      const from = (location.state as { from?: string } | null)?.from;
      navigate(from && from !== '/login' ? from : '/dashboard', { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to sign in right now');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="flex flex-col justify-center px-6 py-10 sm:px-12">
        <div className="mx-auto w-full max-w-sm">
          <div className="mb-8 flex items-center gap-2">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-600 text-white">
              <svg viewBox="0 0 32 32" className="h-5 w-5" aria-hidden="true">
                <path d="M7 21.5 13 12l5 6.5L21 11l4 10.5" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </span>
            <div>
              <p className="text-sm font-semibold text-slate-900 dark:text-slate-50">TeamPulse</p>
              <p className="text-[10px] uppercase tracking-wider text-slate-400">Delivery intelligence</p>
            </div>
          </div>

          <h1 className="text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-50">Sign in to your workspace</h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Track projects, teams, tasks, blockers and delivery risk in one place.
          </p>

          <form onSubmit={submit} className="mt-7 space-y-4" noValidate>
            <Field label="Work email" required htmlFor="email">
              <div className="relative">
                <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <Input
                  id="email"
                  type="email"
                  autoComplete="email"
                  required
                  className="pl-9"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="you@company.com"
                />
              </div>
            </Field>

            <Field label="Password" required htmlFor="password">
              <div className="relative">
                <KeyRound className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <Input
                  id="password"
                  type="password"
                  autoComplete="current-password"
                  required
                  className="pl-9"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  placeholder="••••••••"
                />
              </div>
            </Field>

            {error ? (
              <div role="alert" className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-300">
                <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{error}</span>
              </div>
            ) : null}

            <Button type="submit" size="lg" className="w-full" loading={loading} icon={<ArrowRight className="h-4 w-4" />}>
              Sign in
            </Button>
          </form>

          <p className="mt-4 text-sm text-slate-500 dark:text-slate-400">
            New here?{' '}
            <Link to="/register" className="font-medium text-brand-600 hover:underline dark:text-brand-300">
              Create a workspace
            </Link>
          </p>

          <div className="mt-8 rounded-xl border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
              Demo accounts (seeded)
            </p>
            <div className="mt-2 grid gap-1.5">
              {DEMO_ACCOUNTS.map((account) => (
                <button
                  key={account.email}
                  type="button"
                  onClick={() => {
                    setEmail(account.email);
                    setPassword(account.password);
                    setError(null);
                  }}
                  className="flex items-center justify-between rounded-lg px-2 py-1.5 text-left text-[11px] text-slate-600 transition hover:bg-slate-50 dark:text-slate-300 dark:hover:bg-slate-800"
                >
                  <span className="font-medium">{account.label}</span>
                  <span className="font-mono text-[10px] text-slate-400">{account.email}</span>
                </button>
              ))}
            </div>
          </div>

          <p className="mt-6 text-[11px] tracking-wide text-slate-400 dark:text-slate-500">
            Built by Nalla Leela Bhavani
          </p>
        </div>
      </div>

      <div className="relative hidden overflow-hidden bg-slate-900 lg:block">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_20%_20%,rgba(79,70,229,0.55),transparent_55%),radial-gradient(circle_at_80%_70%,rgba(14,165,233,0.35),transparent_50%)]" />
        <div className="relative flex h-full flex-col justify-between p-12 text-white">
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-white/60">TeamPulse platform</p>
          <div className="max-w-md">
            <h2 className="text-3xl font-semibold leading-tight">
              See which teams are on track — and which are not — before the deadline slips.
            </h2>
            <ul className="mt-8 space-y-3 text-sm text-white/80">
              <li>• Weighted, automatically calculated project and team progress</li>
              <li>• Rule-based health scoring with explicit reasons and recommendations</li>
              <li>• Task dependency graph with cycle prevention and delay detection</li>
              <li>• Real-time Kanban, blockers and notifications over WebSockets</li>
            </ul>
          </div>
          <div className="flex gap-6 text-xs text-white/60">
            <span>FastAPI · PostgreSQL</span>
            <span>React · TypeScript</span>
            <span>Role-based access</span>
          </div>
        </div>
      </div>
    </div>
  );
}
