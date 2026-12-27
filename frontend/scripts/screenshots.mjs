import { chromium } from 'playwright';

const BASE = 'http://127.0.0.1:5173';
const OUT = '/home/user/teampulse/docs/screenshots';

const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 1440, height: 980 }, deviceScaleFactor: 1 });
const page = await context.newPage();
const errors = [];
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
page.on('pageerror', (e) => errors.push(String(e)));

async function shot(name, full = false) {
  await page.waitForTimeout(900);
  await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: full });
  console.log('captured', name);
}

async function login(email, password) {
  await page.goto(`${BASE}/login`, { waitUntil: 'domcontentloaded' });
  await page.evaluate(() => localStorage.clear());
  await page.goto(`${BASE}/login`, { waitUntil: 'networkidle' });
  await page.fill('#email', email);
  await page.fill('#password', password);
  await page.click('button[type="submit"]');
  await page.waitForURL('**/dashboard', { timeout: 20000 });
  await page.waitForLoadState('networkidle');
}

// 1. login page
await page.goto(`${BASE}/login`, { waitUntil: 'networkidle' });
await shot('01-login');

// 2. project manager dashboard
await login('priya.nair@teampulse.dev', 'Password@123');
await shot('02-dashboard-project-manager', true);

// 3. projects list
await page.click('a[href="/projects"]');
await page.waitForSelector('text=Aurora Commerce Platform', { timeout: 20000 });
await shot('03-projects');

// 4. project detail (health + milestones)
await page.click('text=Aurora Commerce Platform');
await page.waitForSelector('text=Health assessment', { timeout: 20000 });
await shot('04-project-overview', true);

// 5. kanban board
await page.click('button[role="tab"]:has-text("Kanban")');
await page.waitForSelector('text=To Do', { timeout: 20000 });
await shot('05-kanban-board');

// 6. task detail modal with dependencies
await page.click('article:has-text("Checkout entry point")');
await page.waitForSelector('text=Assignee', { timeout: 20000 });
await page.click('button[role="tab"]:has-text("Dependencies")');
await shot('06-task-dependencies');

// 7. blockers
await page.keyboard.press('Escape');
await page.click('a[href="/blockers"]');
await page.waitForSelector('text=Payment provider sandbox outage', { timeout: 20000 });
await shot('07-blockers');

// 8. analytics
await page.click('a[href="/analytics"]');
await page.waitForSelector('text=Workload monitoring', { timeout: 20000 });
await shot('08-analytics', true);

// 9. project health
await page.click('a[href="/health"]');
await page.waitForSelector('text=How classification works', { timeout: 20000 });
await shot('09-project-health', true);

// 10. dark mode dashboard
await page.click('a[href="/dashboard"]');
await page.waitForSelector('text=Completion trend', { timeout: 20000 });
await page.click('button[aria-label="Switch to dark mode"]');
await shot('10-dashboard-dark');

// 11. developer view
await page.click('button[aria-label="Switch to light mode"]');
await login('sara.khan@teampulse.dev', 'Password@123');
await shot('11-dashboard-developer', true);

// 12. mobile responsiveness
await page.setViewportSize({ width: 414, height: 900 });
await page.goto(`${BASE}/dashboard`, { waitUntil: 'networkidle' });
await shot('12-mobile-dashboard');

// 13. sprint planning + burndown (Phase 2) - back to the planner account
await page.setViewportSize({ width: 1440, height: 1100 });
await login('priya.nair@teampulse.dev', 'Password@123');
await page.goto(`${BASE}/sprints`, { waitUntil: 'networkidle' });
await page.selectOption('#sprint-project', { label: 'AURORA · Aurora Commerce Platform' });
await page.waitForTimeout(1500);
await shot('13-sprints-burndown', true);

// 14. workload distribution + recommendations (Phase 2)
await page.goto(`${BASE}/workload`, { waitUntil: 'networkidle' });
await page.selectOption('#workload-project', { label: 'AURORA · Aurora Commerce Platform' });
await page.waitForTimeout(1500);
await shot('14-workload-recommendations', true);

// 15. GitHub integration (Phase 2)
await page.goto(`${BASE}/github`, { waitUntil: 'networkidle' });
await page.waitForTimeout(1500);
await shot('15-github-integration', true);

// 16. repository activity inside a project
await page.goto(`${BASE}/projects`, { waitUntil: 'networkidle' });
await page.waitForSelector('text=Aurora Commerce Platform', { timeout: 20000 });
await page.click('text=Aurora Commerce Platform');
await page.waitForLoadState('networkidle');
await page.click('text=Code activity');
await page.waitForTimeout(1500);
await shot('16-project-code-activity', true);

// 17. task-level commit / PR links
await page.goto(`${BASE}/tasks`, { waitUntil: 'networkidle' });
await page.waitForTimeout(1200);
await page.selectOption('select[aria-label="Select project"]', { label: 'AURORA · Aurora Commerce Platform' });
await page.waitForTimeout(1500);
await page.getByRole('button', { name: /^List$/ }).click();
await page.waitForTimeout(2000);
await page.getByText('Catalogue service v2 API').first().click();
await page.waitForTimeout(2000);
await page.locator('[role=dialog]').getByRole('tab', { name: /Code/ }).click();
await page.waitForTimeout(1200);
await shot('17-task-code-links');

// 18. security audit log (admin only)
await login('admin@teampulse.dev', 'Admin@12345');
await page.goto(`${BASE}/security`, { waitUntil: 'networkidle' });
await page.waitForTimeout(1500);
await shot('18-security-log', true);

console.log('console errors:', errors.length ? errors.slice(0, 5) : 'none');
await browser.close();
