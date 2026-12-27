"""Demo data seeder.

Creates one organization ("Northwind Commerce") with an e-commerce delivery programme,
four roles, three active/recent projects, multiple teams, realistic tasks, dependencies,
blockers, comments, notifications and activity history.

Run:  python -m app.seed.seed [--force]
All demo passwords follow the pattern documented in the README and are NOT production safe.
"""
from __future__ import annotations

import argparse
import random
import sys
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.activity_log import ActivityLog
from app.models.blocker import Blocker
from app.models.enums import BlockerStatus, MilestoneStatus, Priority, ProjectStatus, TaskStatus, UserRole
from app.models.milestone import ProjectMilestone
from app.models.notification import Notification
from app.models.organization import Organization
from app.models.project import Project, ProjectMember
from app.models.task import Task
from app.models.team import Team, TeamMember
from app.models.user import User
from app.services import blocker_service, project_service, task_service, team_service
from app.schemas.blocker import BlockerCreate
from app.schemas.project import MilestoneCreate, ProjectCreate
from app.schemas.task import TaskCreate, TaskUpdate
from app.schemas.team import TeamCreate

PASSWORD = "Password@123"
ADMIN_PASSWORD = "Admin@12345"
random.seed(42)

TODAY = date.today()

DEMO_USERS = [
    # (email, full name, role, job title, avatar colour)
    ("admin@teampulse.dev", "Ananya Rao", UserRole.ADMIN, "Head of Engineering", "#4F46E5"),
    ("priya.nair@teampulse.dev", "Priya Nair", UserRole.PROJECT_MANAGER, "Program Manager", "#0EA5E9"),
    ("arjun.mehta@teampulse.dev", "Arjun Mehta", UserRole.PROJECT_MANAGER, "Delivery Manager", "#7C3AED"),
    ("neha.shah@teampulse.dev", "Neha Shah", UserRole.TEAM_LEADER, "Backend Lead", "#059669"),
    ("rohit.verma@teampulse.dev", "Rohit Verma", UserRole.TEAM_LEADER, "Frontend Lead", "#D97706"),
    ("kabir.singh@teampulse.dev", "Kabir Singh", UserRole.TEAM_LEADER, "QA & Data Lead", "#DB2777"),
    ("isha.gupta@teampulse.dev", "Isha Gupta", UserRole.DEVELOPER, "Backend Engineer", "#0891B2"),
    ("daniel.fernandes@teampulse.dev", "Daniel Fernandes", UserRole.DEVELOPER, "Backend Engineer", "#DC2626"),
    ("sara.khan@teampulse.dev", "Sara Khan", UserRole.DEVELOPER, "Frontend Engineer", "#4F46E5"),
    ("vikram.iyer@teampulse.dev", "Vikram Iyer", UserRole.DEVELOPER, "Frontend Engineer", "#0EA5E9"),
    ("meera.pillai@teampulse.dev", "Meera Pillai", UserRole.DEVELOPER, "Full-stack Engineer", "#7C3AED"),
    ("aditya.rao@teampulse.dev", "Aditya Rao", UserRole.DEVELOPER, "QA Engineer", "#059669"),
    ("lena.zhao@teampulse.dev", "Lena Zhao", UserRole.DEVELOPER, "Data Engineer", "#D97706"),
    ("farhan.ali@teampulse.dev", "Farhan Ali", UserRole.DEVELOPER, "Mobile Engineer", "#DB2777"),
    ("tanvi.desai@teampulse.dev", "Tanvi Desai", UserRole.DEVELOPER, "Backend Engineer", "#0891B2"),
    ("sameer.joshi@teampulse.dev", "Sameer Joshi", UserRole.DEVELOPER, "Platform Engineer", "#DC2626"),
]


def _user(users: dict[str, User], email: str) -> User:
    return users[email]


def reset(db) -> None:
    from app.models.availability import UserTimeOff
    from app.models.github import GitHubConnection, GitHubLink, GitHubRepository
    from app.models.security import RefreshToken, SecurityEvent
    from app.models.sprint import Sprint

    for model in (
        GitHubLink,
        GitHubRepository,
        GitHubConnection,
        RefreshToken,
        SecurityEvent,
        UserTimeOff,
        Notification,
        ActivityLog,
        Blocker,
        Sprint,
        Task,
        ProjectMilestone,
        Team,
        Project,
        ProjectMember,
        TeamMember,
        User,
        Organization,
    ):
        db.query(model).delete()
    db.commit()


def seed(db) -> None:
    # -- organization & users ------------------------------------------------
    org = Organization(
        name="Northwind Commerce",
        slug="northwind",
        description="E-commerce platform engineering group (demo organization).",
    )
    db.add(org)
    db.flush()

    users: dict[str, User] = {}
    for email, full_name, role, title, colour in DEMO_USERS:
        user = User(
            organization_id=org.id,
            email=email,
            full_name=full_name,
            hashed_password=hash_password(ADMIN_PASSWORD if role == UserRole.ADMIN else PASSWORD),
            role=role,
            job_title=title,
            avatar_color=colour,
        )
        db.add(user)
        users[email] = user
    db.flush()

    admin = users["admin@teampulse.dev"]
    priya = users["priya.nair@teampulse.dev"]
    arjun = users["arjun.mehta@teampulse.dev"]
    neha = users["neha.shah@teampulse.dev"]
    rohit = users["rohit.verma@teampulse.dev"]
    kabir = users["kabir.singh@teampulse.dev"]
    isha = users["isha.gupta@teampulse.dev"]
    daniel = users["daniel.fernandes@teampulse.dev"]
    sara = users["sara.khan@teampulse.dev"]
    vikram = users["vikram.iyer@teampulse.dev"]
    meera = users["meera.pillai@teampulse.dev"]
    aditya = users["aditya.rao@teampulse.dev"]
    lena = users["lena.zhao@teampulse.dev"]
    farhan = users["farhan.ali@teampulse.dev"]
    tanvi = users["tanvi.desai@teampulse.dev"]
    sameer = users["sameer.joshi@teampulse.dev"]

    # -- project 1: Aurora Commerce Platform (healthy, in flight) ------------
    aurora = project_service.create_project(
        db,
        actor=priya,
        payload=ProjectCreate(
            key="AURORA",
            name="Aurora Commerce Platform",
            description=(
                "Core storefront and order management platform powering the Northwind e-commerce "
                "experience: catalogue, cart, checkout and fulfilment services."
            ),
            start_date=TODAY - timedelta(days=60),
            deadline=TODAY + timedelta(days=45),
            priority=Priority.HIGH,
            status=ProjectStatus.ACTIVE,
        ),
    )

    backend_team = team_service.create_team(
        db,
        actor=priya,
        payload=TeamCreate(
            project_id=aurora.id,
            name="Aurora Backend",
            description="Catalog, cart, orders and pricing services.",
            leader_id=neha.id,
            member_ids=[isha.id, daniel.id, tanvi.id, sameer.id],
        ),
    )
    storefront_team = team_service.create_team(
        db,
        actor=priya,
        payload=TeamCreate(
            project_id=aurora.id,
            name="Aurora Storefront",
            description="Customer-facing React storefront and design system.",
            leader_id=rohit.id,
            member_ids=[sara.id, vikram.id, meera.id, farhan.id],
        ),
    )
    qa_team = team_service.create_team(
        db,
        actor=priya,
        payload=TeamCreate(
            project_id=aurora.id,
            name="Aurora QA",
            description="Automation, regression and release verification.",
            leader_id=kabir.id,
            member_ids=[aditya.id, lena.id],
        ),
    )

    # -- project 2: Checkout Revamp (at risk) -------------------------------
    checkout = project_service.create_project(
        db,
        actor=priya,
        payload=ProjectCreate(
            key="CHKOUT",
            name="One-Page Checkout Revamp",
            description=(
                "Replace the four-step checkout with a single-page flow, add saved payment methods "
                "and reduce abandonment on mobile."
            ),
            start_date=TODAY - timedelta(days=30),
            deadline=TODAY + timedelta(days=10),
            priority=Priority.CRITICAL,
            status=ProjectStatus.ACTIVE,
        ),
    )
    checkout_team = team_service.create_team(
        db,
        actor=priya,
        payload=TeamCreate(
            project_id=checkout.id,
            name="Checkout Squad",
            description="Payment APIs plus the new checkout UI.",
            leader_id=rohit.id,
            member_ids=[sara.id, meera.id, isha.id, daniel.id, aditya.id],
        ),
    )

    # -- project 3: Seller Analytics (planning) ----------------------------
    analytics_project = project_service.create_project(
        db,
        actor=arjun,
        payload=ProjectCreate(
            key="SELLER",
            name="Seller Analytics Suite",
            description="Self-serve dashboards for marketplace sellers: sales, returns and inventory velocity.",
            start_date=TODAY - timedelta(days=12),
            deadline=TODAY + timedelta(days=95),
            priority=Priority.MEDIUM,
            status=ProjectStatus.PLANNING,
        ),
    )
    analytics_team = team_service.create_team(
        db,
        actor=arjun,
        payload=TeamCreate(
            project_id=analytics_project.id,
            name="Analytics Engineering",
            description="Warehouse models and dashboard APIs.",
            leader_id=kabir.id,
            member_ids=[lena.id, tanvi.id, sameer.id],
        ),
    )

    # -- project 4: Loyalty MVP (completed, for analytics history) ----------
    loyalty = project_service.create_project(
        db,
        actor=arjun,
        payload=ProjectCreate(
            key="LOYALTY",
            name="Loyalty Points MVP",
            description="Points ledger and redemption flow for the Northwind rewards programme.",
            start_date=TODAY - timedelta(days=150),
            deadline=TODAY - timedelta(days=20),
            priority=Priority.LOW,
            status=ProjectStatus.COMPLETED,
        ),
    )

    # -- milestones --------------------------------------------------------
    milestones = [
        (aurora, "Catalogue service GA", TODAY - timedelta(days=20), MilestoneStatus.COMPLETED),
        (aurora, "Cart & pricing v2", TODAY + timedelta(days=6), MilestoneStatus.IN_PROGRESS),
        (aurora, "Peak-season readiness", TODAY + timedelta(days=38), MilestoneStatus.PENDING),
        (checkout, "Payment API contract frozen", TODAY - timedelta(days=4), MilestoneStatus.MISSED),
        (checkout, "Checkout beta to 10% traffic", TODAY + timedelta(days=8), MilestoneStatus.PENDING),
        (analytics_project, "Data model sign-off", TODAY + timedelta(days=25), MilestoneStatus.PENDING),
        (loyalty, "Rewards launch", TODAY - timedelta(days=25), MilestoneStatus.COMPLETED),
    ]
    for project, name, due, status in milestones:
        db.add(
            ProjectMilestone(
                project_id=project.id,
                name=name,
                due_date=due,
                status=status,
                completed_at=datetime.now(timezone.utc) if status == MilestoneStatus.COMPLETED else None,
            )
        )
    db.flush()

    # -- tasks -------------------------------------------------------------
    def make_task(project, team, title, description, assignee, priority, status, start_offset, due_offset,
                  estimated, progress=0, weight=1.0, creator=None):
        actor = creator or (priya if project.manager_id == priya.id else arjun)
        created = task_service.create_task(
            db,
            actor=actor,
            payload=TaskCreate(
                project_id=project.id,
                team_id=team.id if team else None,
                title=title,
                description=description,
                assignee_id=assignee.id if assignee else None,
                priority=priority,
                status=TaskStatus.TODO,
                start_date=min(TODAY + timedelta(days=start_offset), project.deadline),
                due_date=min(TODAY + timedelta(days=due_offset), project.deadline),
                estimated_hours=estimated,
                weight=weight,
            ),
        )
        if status != TaskStatus.TODO:
            created.status = status
            created.progress = 100 if status == TaskStatus.COMPLETED else progress
            if status == TaskStatus.COMPLETED:
                created.completed_at = datetime.now(timezone.utc) - timedelta(days=random.randint(1, 20))
        else:
            created.progress = progress
        db.flush()
        return created

    aurora_tasks = {}
    specs = [
        # key, team, title, desc, assignee, priority, status, start, due, est, progress, weight
        ("catalogue", backend_team, "Catalogue service v2 API", "GraphQL catalogue endpoint with faceted search.", isha,
         Priority.HIGH, TaskStatus.COMPLETED, -58, -30, 40, 100, 3.0),
        ("auth_api", backend_team, "Customer authentication API", "JWT auth, refresh tokens and device sessions.", daniel,
         Priority.CRITICAL, TaskStatus.COMPLETED, -55, -25, 32, 100, 3.0),
        ("auth_ui", storefront_team, "Login & session UI integration", "Wire the storefront to the authentication API.", sara,
         Priority.HIGH, TaskStatus.IN_REVIEW, -20, 3, 24, 85, 2.0),
        ("cart_api", backend_team, "Server-side cart persistence", "Redis-backed cart with merge-on-login.", tanvi,
         Priority.HIGH, TaskStatus.IN_PROGRESS, -18, 8, 30, 55, 2.0),
        ("cart_ui", storefront_team, "Cart drawer redesign", "Slide-over cart with optimistic updates.", vikram,
         Priority.MEDIUM, TaskStatus.IN_PROGRESS, -16, 6, 20, 45, 1.5),
        ("pricing", backend_team, "Dynamic pricing rules engine", "Promotions, coupons and tier pricing.", sameer,
         Priority.HIGH, TaskStatus.IN_PROGRESS, -14, 12, 36, 30, 2.0),
        ("search", storefront_team, "Search & filter experience", "Typo-tolerant search with facets.", meera,
         Priority.MEDIUM, TaskStatus.TODO, -2, 20, 28, 0, 1.5),
        ("checkout_link", storefront_team, "Checkout entry point", "Link new checkout route into the storefront.", rohit,
         Priority.HIGH, TaskStatus.BLOCKED, -10, -2, 16, 20, 1.0),
        ("regression", qa_team, "Regression suite for catalogue", "Playwright suite covering catalogue flows.", aditya,
         Priority.MEDIUM, TaskStatus.COMPLETED, -40, -18, 18, 100, 1.0),
        ("perf", qa_team, "Peak-season load test", "k6 load test at 5x expected traffic.", lena,
         Priority.HIGH, TaskStatus.TODO, 5, 25, 20, 0, 1.5),
        ("docs", backend_team, "API documentation refresh", "OpenAPI docs and integration guide.", daniel,
         Priority.LOW, TaskStatus.TODO, 0, 28, 8, 0, 1.0),
        ("a11y", storefront_team, "Accessibility audit fixes", "WCAG AA fixes for storefront components.", sara,
         Priority.MEDIUM, TaskStatus.BLOCKED, -8, 2, 12, 10, 1.0),
        ("orders", backend_team, "Order fulfilment webhooks", "Partner webhooks with retry + DLQ.", isha,
         Priority.HIGH, TaskStatus.IN_REVIEW, -22, 1, 26, 80, 2.0),
        ("mobile", storefront_team, "Mobile storefront polish", "Fix navigation and tap targets on small screens.", farhan,
         Priority.MEDIUM, TaskStatus.IN_PROGRESS, -12, 9, 18, 50, 1.5),
    ]
    for key, team, title, desc, assignee, priority, status, start, due, est, progress, weight in specs:
        aurora_tasks[key] = make_task(
            aurora, team, title, desc, assignee, priority, status, start, due, est, progress, weight
        )

    checkout_tasks = {}
    checkout_specs = [
        ("payment_api", checkout_team, "Payment gateway API v2", "Idempotent payment intents with 3DS support.", isha,
         Priority.CRITICAL, TaskStatus.IN_PROGRESS, -28, -6, 45, 60, 3.0),
        ("checkout_ui", checkout_team, "Single-page checkout UI", "One-page form with inline validation.", sara,
         Priority.CRITICAL, TaskStatus.BLOCKED, -26, -3, 40, 35, 3.0),
        ("address", checkout_team, "Address autocomplete", "Google Places integration with manual fallback.", meera,
         Priority.HIGH, TaskStatus.COMPLETED, -24, -12, 18, 100, 1.5),
        ("saved_cards", checkout_team, "Saved payment methods", "Tokenised card storage and CVV re-entry.", daniel,
         Priority.HIGH, TaskStatus.TODO, -4, 7, 26, 0, 2.0),
        ("abandon", checkout_team, "Abandonment analytics", "Funnel events for checkout drop-off.", meera,
         Priority.MEDIUM, TaskStatus.TODO, 0, 9, 14, 0, 1.0),
        ("e2e_checkout", checkout_team, "Checkout E2E automation", "Cypress flow across payment providers.", aditya,
         Priority.HIGH, TaskStatus.TODO, 2, 10, 20, 0, 1.5),
    ]
    for key, team, title, desc, assignee, priority, status, start, due, est, progress, weight in checkout_specs:
        checkout_tasks[key] = make_task(
            checkout, team, title, desc, assignee, priority, status, start, due, est, progress, weight
        )

    analytics_specs = [
        ("warehouse", analytics_team, "Warehouse schema design", "Star schema for sales, returns, inventory.", lena,
         Priority.HIGH, TaskStatus.IN_PROGRESS, -10, 14, 30, 40, 2.0),
        ("dash_api", analytics_team, "Seller dashboard API", "Aggregated metrics endpoints with caching.", tanvi,
         Priority.MEDIUM, TaskStatus.TODO, 0, 30, 24, 0, 1.5),
        ("ingest", analytics_team, "Event ingestion pipeline", "Kafka consumer into the warehouse.", sameer,
         Priority.HIGH, TaskStatus.TODO, 5, 40, 32, 0, 2.0),
    ]
    analytics_tasks = {}
    for key, team, title, desc, assignee, priority, status, start, due, est, progress, weight in analytics_specs:
        analytics_tasks[key] = make_task(
            analytics_project, team, title, desc, assignee, priority, status, start, due, est, progress, weight
        )

    loyalty_specs = [
        ("ledger", None, "Points ledger service", "Append-only ledger with idempotent accrual.", tanvi,
         Priority.HIGH, TaskStatus.COMPLETED, -140, -100, 30, 100, 2.0),
        ("redeem", None, "Redemption flow", "Apply points at checkout.", meera,
         Priority.MEDIUM, TaskStatus.COMPLETED, -110, -60, 22, 100, 1.5),
        ("rewards_ui", None, "Rewards centre UI", "Balance and history screens.", vikram,
         Priority.LOW, TaskStatus.COMPLETED, -100, -30, 16, 100, 1.0),
    ]
    loyalty_tasks = {}
    for key, team, title, desc, assignee, priority, status, start, due, est, progress, weight in loyalty_specs:
        loyalty_tasks[key] = make_task(
            loyalty, team, title, desc, assignee, priority, status, start, due, est, progress, weight,
            creator=arjun,
        )

    # -- dependencies ------------------------------------------------------
    dependencies = [
        (aurora_tasks["auth_ui"], aurora_tasks["auth_api"]),
        (aurora_tasks["cart_ui"], aurora_tasks["cart_api"]),
        (aurora_tasks["checkout_link"], aurora_tasks["cart_api"]),
        (aurora_tasks["orders"], aurora_tasks["pricing"]),
        (checkout_tasks["checkout_ui"], checkout_tasks["payment_api"]),
        (checkout_tasks["saved_cards"], checkout_tasks["payment_api"]),
        (checkout_tasks["e2e_checkout"], checkout_tasks["checkout_ui"]),
    ]
    for dependent, prerequisite in dependencies:
        task_service.add_dependency(db, actor=priya, task=dependent, prerequisite_id=prerequisite.id)

    # -- comments ----------------------------------------------------------
    task_service.add_comment(
        db, actor=rohit, task=checkout_tasks["checkout_ui"],
        body="Blocked on the payment intent contract - the UI cannot finalise the confirm step until v2 lands.",
    )
    task_service.add_comment(
        db, actor=priya, task=checkout_tasks["payment_api"],
        body="3DS callback handling is done; wrapping up webhook retries today. New contract ETA is tomorrow.",
    )
    task_service.add_comment(
        db, actor=sara, task=aurora_tasks["auth_ui"],
        body="Session refresh works end to end. Ready for review once QA signs off the edge cases.",
    )
    task_service.add_comment(
        db, actor=priya, task=aurora_tasks["cart_api"],
        body="Please keep the merge-on-login path behind a feature flag for the beta cohort.",
    )

    # -- blockers ----------------------------------------------------------
    blockers = [
        (checkout, checkout_tasks["payment_api"], "Payment provider sandbox outage",
         "The provider sandbox rejects 3DS callbacks intermittently, blocking contract verification.",
         Priority.CRITICAL, BlockerStatus.OPEN, isha),
        (checkout, checkout_tasks["checkout_ui"], "Payment API contract not final",
         "Single-page checkout cannot be completed until the payment intent contract is frozen.",
         Priority.CRITICAL, BlockerStatus.INVESTIGATING, rohit),
        (aurora, aurora_tasks["a11y"], "Design tokens missing for focus states",
         "Accessibility fixes need approved focus-ring tokens from the design system.",
         Priority.HIGH, BlockerStatus.OPEN, sara),
        (aurora, aurora_tasks["checkout_link"], "Checkout entry point blocked",
         "The storefront checkout entry point cannot ship until the cart API is stable.",
         Priority.MEDIUM, BlockerStatus.OPEN, meera),
        (analytics_project, None, "Warehouse access credentials pending",
         "Snowflake read replica credentials are still with platform security.",
         Priority.MEDIUM, BlockerStatus.RESOLVED, lena),
        (loyalty, loyalty_tasks["ledger"], "Ledger double-write on retry",
         "Retries duplicated accrual entries; fixed with an idempotency key.",
         Priority.HIGH, BlockerStatus.RESOLVED, tanvi),
    ]
    for project, task, title, description, severity, status, reporter in blockers:
        blocker = blocker_service.create_blocker(
            db,
            actor=reporter,
            payload=BlockerCreate(
                project_id=project.id,
                task_id=task.id if task else None,
                title=title,
                description=description,
                severity=severity,
            ),
        )
        if status != BlockerStatus.OPEN:
            blocker.status = status
            if status == BlockerStatus.RESOLVED:
                blocker.resolved_by_id = priya.id if project.manager_id == priya.id else arjun.id
                blocker.resolved_at = datetime.now(timezone.utc) - timedelta(days=2)
        db.flush()

    # -- backdate created timestamps so trend charts look realistic --------
    now = datetime.now(timezone.utc)
    all_tasks = list(db.execute(select(Task)).scalars().all())
    for task in all_tasks:
        age = random.randint(3, 55)
        task.created_at = now - timedelta(days=age, hours=random.randint(0, 20))
        if task.status == TaskStatus.COMPLETED and not task.completed_at:
            task.completed_at = task.created_at + timedelta(days=min(age - 1, random.randint(2, 14)))
    db.flush()

    # -- agile sprints -----------------------------------------------------
    from app.models.enums import SprintStatus
    from app.models.sprint import Sprint

    def make_sprint(project, name, goal, start_offset, end_offset, status, sprint_tasks,
                    capacity_hours=None, creator=None):
        sprint = Sprint(
            project_id=project.id,
            name=name,
            goal=goal,
            status=status,
            start_date=TODAY + timedelta(days=start_offset),
            end_date=TODAY + timedelta(days=end_offset),
            capacity_hours=capacity_hours,
            created_by_id=(creator or priya).id,
            started_at=datetime.now(timezone.utc) - timedelta(days=max(0, -start_offset)),
            completed_at=(
                datetime.now(timezone.utc) - timedelta(days=max(0, -end_offset))
                if status == SprintStatus.COMPLETED
                else None
            ),
        )
        db.add(sprint)
        db.flush()
        for position, task in enumerate(sprint_tasks):
            task.sprint_id = sprint.id
            task.sprint_position = position
        total = round(sum(float(t.weight or 1.0) for t in sprint_tasks), 2)
        done = round(sum(float(t.weight or 1.0) for t in sprint_tasks if t.status == TaskStatus.COMPLETED), 2)
        sprint.committed_points = total
        if status == SprintStatus.COMPLETED:
            sprint.completed_points = done
            sprint.carried_over_points = round(total - done, 2)
        db.flush()
        return sprint

    aurora_sprint_tasks = [
        t for t in aurora_tasks.values() if t.status != TaskStatus.COMPLETED
    ][:6]
    make_sprint(
        aurora,
        "Aurora Sprint 14",
        "Land the checkout entry point and stabilise catalogue performance.",
        -6,
        8,
        SprintStatus.ACTIVE,
        aurora_sprint_tasks,
        capacity_hours=320,
    )
    closed_tasks = [
        t for t in list(aurora_tasks.values()) + list(checkout_tasks.values()) if t.status == TaskStatus.COMPLETED
    ][:5]
    make_sprint(
        aurora,
        "Aurora Sprint 13",
        "Catalogue API v2 and authentication hardening.",
        -27,
        -13,
        SprintStatus.COMPLETED,
        closed_tasks,
        capacity_hours=300,
    )
    make_sprint(
        analytics_project,
        "Seller Analytics Sprint 1",
        "Ship the seller reporting foundation.",
        -3,
        11,
        SprintStatus.ACTIVE,
        list(analytics_tasks.values())[:4],
        capacity_hours=240,
        creator=arjun,
    )
    make_sprint(
        analytics_project,
        "Seller Analytics Sprint 0",
        "Discovery and data pipeline spike.",
        -20,
        -8,
        SprintStatus.COMPLETED,
        [],
        capacity_hours=160,
        creator=arjun,
    )
    db.flush()

    # -- availability & capacity ------------------------------------------
    from app.models.availability import UserTimeOff
    from app.models.enums import TimeOffStatus

    meera.capacity_hours_per_week = 24.0  # part-time allocation
    for owner, start_offset, end_offset, hours, reason in [
        (sara, 2, 7, 8.0, "Annual leave"),
        (vikram, 0, 3, 4.0, "On-call rotation"),
        (daniel, 9, 12, 8.0, "Conference"),
    ]:
        db.add(
            UserTimeOff(
                user_id=owner.id,
                start_date=TODAY + timedelta(days=start_offset),
                end_date=TODAY + timedelta(days=end_offset),
                hours_per_day=hours,
                reason=reason,
                status=TimeOffStatus.APPROVED,
            )
        )
    db.flush()

    # -- GitHub integration (deterministic mock API - no external calls) ---
    from app.services import github_service

    github_service.connect(db, actor=priya, token="ghp_demo_mock_token_not_a_real_secret")
    for project, repos in [
        (aurora, ["northwind/aurora-commerce", "northwind/design-system"]),
        (checkout, ["northwind/checkout-service"]),
    ]:
        for full_name in repos:
            try:
                github_service.link_repository(db, actor=priya, project_id=project.id, full_name=full_name)
            except Exception:  # noqa: BLE001 - already linked
                pass
        try:
            github_service.sync_project(db, actor=priya, project_id=project.id)
        except Exception:  # noqa: BLE001
            pass
    db.flush()

    # -- notifications for the demo users ---------------------------------
    notification_specs = [
        (priya, "BLOCKER_REPORTED", "Critical blocker reported",
         "Isha Gupta reported \"Payment provider sandbox outage\" on CHKOUT."),
        (neha, "TASK_ASSIGNED", "New task assigned",
         "Priya Nair assigned you \"Order fulfilment webhooks\" in AURORA."),
        (rohit, "TASK_OVERDUE", "Task overdue",
         "\"Single-page checkout UI\" in CHKOUT is past its due date."),
        (sara, "BLOCKER_REPORTED", "High blocker reported",
         "\"Design tokens missing for focus states\" needs your input on AURORA."),
        (kabir, "DEADLINE_APPROACHING", "Deadline approaching",
         "\"Cart & pricing v2\" milestone is due in 6 days."),
        (isha, "TASK_ASSIGNED", "Task assigned",
         "\"Payment gateway API v2\" was assigned to you in CHKOUT."),
        (admin, "PROJECT_STATUS_CHANGED", "Project status changed",
         "LOYALTY moved to Completed."),
        (arjun, "DEADLINE_APPROACHING", "Project deadline approaching",
         "SELLER planning review is scheduled for next week."),
    ]
    for user, type_, title, message in notification_specs:
        db.add(
            Notification(
                user_id=user.id,
                type=type_,
                title=title,
                message=message,
                link="/dashboard",
                project_id=None,
                is_read=random.random() < 0.3,
                created_at=now - timedelta(hours=random.randint(1, 72)),
            )
        )
    db.flush()
    db.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed TeamPulse demo data")
    parser.add_argument("--force", action="store_true", help="delete existing data before seeding")
    args = parser.parse_args()

    with SessionLocal() as db:
        existing = db.query(Organization).filter(Organization.slug == "northwind").first()
        if existing and not args.force:
            print("Demo organization already exists. Re-run with --force to reset.")
            return
        if args.force:
            print("Resetting existing data ...")
            reset(db)
        print("Seeding Northwind Commerce demo data ...")
        seed(db)
        print("Done.")
        print("\nDemo credentials")
        print("----------------")
        print(f"ADMIN           admin@teampulse.dev            {ADMIN_PASSWORD}")
        print(f"PROJECT_MANAGER priya.nair@teampulse.dev       {PASSWORD}")
        print(f"PROJECT_MANAGER arjun.mehta@teampulse.dev      {PASSWORD}")
        print(f"TEAM_LEADER     neha.shah@teampulse.dev        {PASSWORD}")
        print(f"TEAM_LEADER     rohit.verma@teampulse.dev      {PASSWORD}")
        print(f"DEVELOPER       sara.khan@teampulse.dev        {PASSWORD}")
        print(f"DEVELOPER       isha.gupta@teampulse.dev       {PASSWORD}")


if __name__ == "__main__":
    sys.exit(main())
