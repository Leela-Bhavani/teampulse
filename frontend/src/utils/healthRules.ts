import type { HealthStatus } from '@/types';

/** Mirrors the documented backend rules (app/services/health_service.py). */
export const healthRulesDoc: { status: HealthStatus; rules: string[] }[] = [
  {
    status: 'ON_TRACK',
    rules: [
      'No overdue tasks, no open critical/high blockers',
      'Progress at or ahead of the expected schedule burn-down',
      'No delayed prerequisites feeding open tasks',
    ],
  },
  {
    status: 'AT_RISK',
    rules: [
      'Any overdue task, or ≥1 unresolved critical/high blocker',
      'Schedule variance worse than 15 points behind plan',
      'Deadline within 7 days and completion below 75%',
      'Open tasks waiting on a delayed prerequisite',
    ],
  },
  {
    status: 'DELAYED',
    rules: [
      'Deadline has passed with tasks still open',
      '5 or more overdue tasks',
      'Schedule variance worse than 30 points behind plan',
    ],
  },
];
