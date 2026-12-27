import { Suspense, lazy } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { AppLayout } from '@/components/layout/AppLayout';
import { ProtectedRoute } from '@/components/layout/ProtectedRoute';
import { AuthProvider } from '@/context/AuthContext';
import { NotificationsProvider } from '@/context/NotificationsContext';
import { RealtimeProvider } from '@/context/RealtimeContext';
import { useAuth } from '@/context/AuthContext';
import LoginPage from '@/pages/LoginPage';
import RegisterPage from '@/pages/RegisterPage';
import DashboardPage from '@/pages/DashboardPage';
import ProjectsPage from '@/pages/ProjectsPage';
import ProjectDetailPage from '@/pages/ProjectDetailPage';
import TeamsPage from '@/pages/TeamsPage';
import TeamDetailPage from '@/pages/TeamDetailPage';
import TasksPage from '@/pages/TasksPage';
import MyWorkPage from '@/pages/MyWorkPage';
import BlockersPage from '@/pages/BlockersPage';
import { LoadingState } from '@/components/ui';

// chart- and table-heavy screens are split out of the initial bundle
const AnalyticsPage = lazy(() => import('@/pages/AnalyticsPage'));
const HealthPage = lazy(() => import('@/pages/HealthPage'));
const SprintsPage = lazy(() => import('@/pages/SprintsPage'));
const WorkloadPage = lazy(() => import('@/pages/WorkloadPage'));
const GitHubPage = lazy(() => import('@/pages/GitHubPage'));
const SecurityPage = lazy(() => import('@/pages/SecurityPage'));

function Lazy({ children }: { children: React.ReactNode }) {
  return <Suspense fallback={<LoadingState label="Loading…" rows={4} />}>{children}</Suspense>;
}
import NotificationsPage from '@/pages/NotificationsPage';
import UsersPage from '@/pages/UsersPage';
import ProfilePage from '@/pages/ProfilePage';
import NotFoundPage from '@/pages/NotFoundPage';

function RealtimeGate({ children }: { children: React.ReactNode }) {
  const { user } = useAuth();
  if (!user) return <>{children}</>;
  return (
    <RealtimeProvider>
      <NotificationsProvider>{children}</NotificationsProvider>
    </RealtimeProvider>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route
        element={
          <ProtectedRoute>
            <RealtimeGate>
              <AppLayout />
            </RealtimeGate>
          </ProtectedRoute>
        }
      >
        <Route index element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/projects" element={<ProjectsPage />} />
        <Route path="/projects/:projectId" element={<ProjectDetailPage />} />
        <Route path="/teams" element={<TeamsPage />} />
        <Route path="/teams/:teamId" element={<TeamDetailPage />} />
        <Route path="/tasks" element={<TasksPage />} />
        <Route path="/my-work" element={<MyWorkPage />} />
        <Route path="/blockers" element={<BlockersPage />} />
        <Route path="/sprints" element={<Lazy>
              <SprintsPage />
            </Lazy>} />
        <Route path="/workload" element={<Lazy>
              <WorkloadPage />
            </Lazy>} />
        <Route path="/github" element={<Lazy>
              <GitHubPage />
            </Lazy>} />
        <Route path="/analytics" element={<Lazy>
              <AnalyticsPage />
            </Lazy>} />
        <Route path="/health" element={<Lazy>
              <HealthPage />
            </Lazy>} />
        <Route path="/notifications" element={<NotificationsPage />} />
        <Route
          path="/users"
          element={
            <ProtectedRoute roles={['ADMIN']}>
              <UsersPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/security"
          element={
            <ProtectedRoute roles={['ADMIN']}>
              <Lazy>
              <SecurityPage />
            </Lazy>
            </ProtectedRoute>
          }
        />
        <Route path="/profile" element={<ProfilePage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}

export { AuthProvider };
