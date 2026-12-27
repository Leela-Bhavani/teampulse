import { useCallback, useEffect, useState } from 'react';
import { KeyRound, LogOut, MonitorSmartphone, Save, ShieldCheck, Trash2 } from 'lucide-react';
import { Avatar, Badge, Button, Card, ConfirmDialog, Field, Input, LoadingState } from '@/components/ui';
import { PageHeader, SectionCard } from '@/components/common';
import { ROLE_LABEL } from '@/utils/constants';
import { formatDate, timeAgo } from '@/utils/format';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { authApi, usersApi } from '@/services';
import { ApiError } from '@/services/api';
import type { SessionInfo } from '@/types';

export default function ProfilePage() {
  const { user, updateUser } = useAuth();
  const toast = useToast();
  const [profile, setProfile] = useState({ full_name: '', job_title: '' });
  const [passwords, setPasswords] = useState({ current_password: '', new_password: '' });
  const [savingProfile, setSavingProfile] = useState(false);
  const [savingPassword, setSavingPassword] = useState(false);
  const [sessions, setSessions] = useState<SessionInfo[]>([]);
  const [confirmSignOutAll, setConfirmSignOutAll] = useState(false);

  const loadSessions = useCallback(async () => {
    try {
      const data = await authApi.sessions();
      setSessions(data.items);
    } catch {
      /* the sessions panel is informational - never block the page on it */
    }
  }, []);

  useEffect(() => {
    void loadSessions();
  }, [loadSessions]);

  const revokeSession = async (id: string) => {
    try {
      await authApi.revokeSession(id);
      toast.success('Session revoked');
      void loadSessions();
    } catch (error) {
      toast.error('Could not revoke session', (error as ApiError).message);
    }
  };

  const signOutEverywhere = async () => {
    try {
      await authApi.revokeAllSessions();
      toast.success('All sessions revoked', 'You will be signed out on every device');
      void loadSessions();
    } catch (error) {
      toast.error('Could not revoke sessions', (error as ApiError).message);
    } finally {
      setConfirmSignOutAll(false);
    }
  };

  useEffect(() => {
    if (user) setProfile({ full_name: user.full_name, job_title: user.job_title ?? '' });
  }, [user]);

  if (!user) return <LoadingState label="Loading profile…" rows={3} />;

  const saveProfile = async () => {
    setSavingProfile(true);
    try {
      const updated = await usersApi.updateProfile({ ...profile, job_title: profile.job_title || null });
      updateUser(updated);
      toast.success('Profile updated');
    } catch (error) {
      toast.error('Could not update profile', (error as ApiError).message);
    } finally {
      setSavingProfile(false);
    }
  };

  const changePassword = async () => {
    if (passwords.new_password.length < 8) {
      toast.error('Password too short', 'Use at least 8 characters with a letter and a digit');
      return;
    }
    setSavingPassword(true);
    try {
      await authApi.changePassword(passwords.current_password, passwords.new_password);
      setPasswords({ current_password: '', new_password: '' });
      toast.success('Password changed');
    } catch (error) {
      toast.error('Could not change password', (error as ApiError).message);
    } finally {
      setSavingPassword(false);
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader title="Profile" description="Your identity, role and security settings." />

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="p-5">
          <div className="flex items-center gap-3">
            <Avatar name={user.full_name} color={user.avatar_color} size="lg" />
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-slate-900 dark:text-slate-50">{user.full_name}</p>
              <p className="truncate text-xs text-slate-500 dark:text-slate-400">{user.email}</p>
            </div>
          </div>
          <dl className="mt-4 space-y-2 text-xs">
            <div className="flex items-center justify-between">
              <dt className="text-slate-500 dark:text-slate-400">Role</dt>
              <dd className="inline-flex items-center gap-1 font-medium text-slate-800 dark:text-slate-200">
                <ShieldCheck className="h-3.5 w-3.5 text-brand-600" /> {ROLE_LABEL[user.role]}
              </dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-slate-500 dark:text-slate-400">Job title</dt>
              <dd className="font-medium text-slate-800 dark:text-slate-200">{user.job_title ?? '—'}</dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-slate-500 dark:text-slate-400">Member since</dt>
              <dd className="font-medium text-slate-800 dark:text-slate-200">{formatDate(user.created_at)}</dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-slate-500 dark:text-slate-400">Status</dt>
              <dd className="font-medium text-emerald-600 dark:text-emerald-400">{user.is_active ? 'Active' : 'Inactive'}</dd>
            </div>
          </dl>
        </Card>

        <SectionCard title="Personal details" subtitle="Visible to your teammates" className="lg:col-span-1">
          <div className="space-y-3.5">
            <Field label="Full name" htmlFor="profile-name">
              <Input id="profile-name" value={profile.full_name} onChange={(event) => setProfile((p) => ({ ...p, full_name: event.target.value }))} />
            </Field>
            <Field label="Job title" htmlFor="profile-title">
              <Input id="profile-title" value={profile.job_title} onChange={(event) => setProfile((p) => ({ ...p, job_title: event.target.value }))} />
            </Field>
            <Button onClick={() => void saveProfile()} loading={savingProfile} icon={<Save className="h-4 w-4" />}>
              Save changes
            </Button>
          </div>
        </SectionCard>

        <SectionCard title="Password" subtitle="Argon2 hashed, never stored in plain text">
          <div className="space-y-3.5">
            <Field label="Current password" required htmlFor="current-password">
              <Input
                id="current-password"
                type="password"
                value={passwords.current_password}
                onChange={(event) => setPasswords((p) => ({ ...p, current_password: event.target.value }))}
              />
            </Field>
            <Field label="New password" required hint="Minimum 8 characters, one letter and one digit" htmlFor="new-password">
              <Input
                id="new-password"
                type="password"
                value={passwords.new_password}
                onChange={(event) => setPasswords((p) => ({ ...p, new_password: event.target.value }))}
              />
            </Field>
            <Button onClick={() => void changePassword()} loading={savingPassword} icon={<KeyRound className="h-4 w-4" />} disabled={!passwords.current_password || !passwords.new_password}>
              Change password
            </Button>
          </div>
        </SectionCard>

        <SectionCard
          title="Active sessions"
          subtitle="Every sign-in keeps a rotating refresh token. Revoke one here and that device loses access immediately."
        >
          <div className="space-y-2">
            {sessions.length ? (
              sessions.map((session) => (
                <div
                  key={session.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 px-3 py-2 text-xs dark:border-slate-800"
                >
                  <div className="flex items-start gap-2">
                    <MonitorSmartphone className="mt-0.5 h-4 w-4 text-slate-400" />
                    <div>
                      <p className="font-medium text-slate-700 dark:text-slate-200">
                        {session.ip_address ?? 'unknown ip'}
                        {session.current ? <Badge tone="brand">this device</Badge> : null}
                      </p>
                      <p className="max-w-md truncate text-[11px] text-slate-500 dark:text-slate-400">
                        {session.user_agent ?? 'unknown client'} · started {timeAgo(session.issued_at)} · expires{' '}
                        {formatDate(session.expires_at)}
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => void revokeSession(session.id)}
                    className="inline-flex items-center gap-1 text-slate-500 transition hover:text-rose-600 dark:text-slate-400"
                  >
                    <Trash2 className="h-3.5 w-3.5" /> revoke
                  </button>
                </div>
              ))
            ) : (
              <p className="text-xs text-slate-500 dark:text-slate-400">No active sessions recorded.</p>
            )}
            <div className="flex justify-end pt-1">
              <Button
                variant="secondary"
                size="sm"
                icon={<LogOut className="h-4 w-4" />}
                onClick={() => setConfirmSignOutAll(true)}
              >
                Sign out everywhere
              </Button>
            </div>
          </div>
        </SectionCard>
      </div>

      <ConfirmDialog
        open={confirmSignOutAll}
        title="Sign out of every device?"
        description="All refresh tokens for your account are revoked. Devices with a live access token lose access when it expires (30 minutes at most)."
        confirmLabel="Sign out everywhere"
        onConfirm={() => void signOutEverywhere()}
        onCancel={() => setConfirmSignOutAll(false)}
      />
    </div>
  );
}
