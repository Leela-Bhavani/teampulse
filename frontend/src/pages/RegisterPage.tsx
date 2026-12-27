import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, TriangleAlert } from 'lucide-react';
import { Button, Field, Input, Select } from '@/components/ui';
import { useAuth } from '@/context/AuthContext';
import { ApiError } from '@/services/api';

export default function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    full_name: '',
    email: '',
    password: '',
    organization_name: '',
    role: 'DEVELOPER',
    job_title: '',
  });
  const [error, setError] = useState<string | null>(null);
  const [details, setDetails] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);

  const update = (key: keyof typeof form) => (event: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm((current) => ({ ...current, [key]: event.target.value }));

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    setDetails([]);
    setLoading(true);
    try {
      await register({
        ...form,
        job_title: form.job_title || undefined,
        organization_name: form.organization_name || undefined,
      });
      navigate('/dashboard', { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
        if (Array.isArray(err.details)) {
          setDetails((err.details as { field: string; message: string }[]).map((d) => `${d.field}: ${d.message}`));
        }
      } else {
        setError('Unable to create your account');
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center px-4 py-10">
      <div className="w-full max-w-md">
        <div className="mb-6 flex items-center gap-2">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-600 text-white">
            <svg viewBox="0 0 32 32" className="h-5 w-5" aria-hidden="true">
              <path d="M7 21.5 13 12l5 6.5L21 11l4 10.5" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </span>
          <div>
            <p className="text-sm font-semibold text-slate-900 dark:text-slate-50">TeamPulse</p>
            <p className="text-[10px] uppercase tracking-wider text-slate-400">Create your workspace</p>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card dark:border-slate-800 dark:bg-slate-900">
          <h1 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-50">Get started</h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            The first member of a new workspace becomes its administrator.
          </p>

          <form onSubmit={submit} className="mt-5 space-y-3.5" noValidate>
            <Field label="Full name" required htmlFor="full_name">
              <Input id="full_name" required value={form.full_name} onChange={update('full_name')} placeholder="Ada Lovelace" />
            </Field>
            <Field label="Work email" required htmlFor="email">
              <Input id="email" type="email" required value={form.email} onChange={update('email')} placeholder="you@company.com" />
            </Field>
            <Field label="Password" required hint="At least 8 characters with one letter and one digit" htmlFor="password">
              <Input id="password" type="password" required value={form.password} onChange={update('password')} />
            </Field>
            <div className="grid gap-3.5 sm:grid-cols-2">
              <Field label="Workspace name" hint="Leave blank to create a new one" htmlFor="org">
                <Input id="org" value={form.organization_name} onChange={update('organization_name')} placeholder="Acme Corp" />
              </Field>
              <Field label="Role" htmlFor="role">
                <Select id="role" value={form.role} onChange={update('role')}>
                  <option value="DEVELOPER">Developer</option>
                  <option value="TEAM_LEADER">Team Leader</option>
                  <option value="PROJECT_MANAGER">Project Manager</option>
                </Select>
              </Field>
            </div>
            <Field label="Job title" htmlFor="job_title">
              <Input id="job_title" value={form.job_title} onChange={update('job_title')} placeholder="Frontend Engineer" />
            </Field>

            {error ? (
              <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-300">
                <p className="flex items-center gap-2 font-medium">
                  <TriangleAlert className="h-4 w-4" /> {error}
                </p>
                {details.length ? (
                  <ul className="mt-1 list-disc pl-6">
                    {details.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                ) : null}
              </div>
            ) : null}

            <Button type="submit" className="w-full" size="lg" loading={loading} icon={<ArrowRight className="h-4 w-4" />}>
              Create account
            </Button>
          </form>

          <p className="mt-4 text-sm text-slate-500 dark:text-slate-400">
            Already have an account?{' '}
            <Link to="/login" className="font-medium text-brand-600 hover:underline dark:text-brand-300">
              Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
