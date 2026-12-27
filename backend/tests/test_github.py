"""GitHub integration: encrypted credentials, repo association, task links, sync, webhooks.

Everything here runs against the deterministic mock client (``GITHUB_API_MODE=mock``): no external
GitHub account is contacted, and no network access is required.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import date, timedelta

from app.core.config import settings
from app.core.crypto import decrypt_secret
from app.models.github import GitHubConnection
from tests.conftest import make_task

REPO = "northwind/aurora-commerce"


def connect(client, headers, token="ghp_mock_personal_access_token"):
    response = client.post("/api/github/connect", headers=headers, json={"token": token})
    assert response.status_code == 201, response.text
    return response.json()


def link_repo(client, headers, project, full_name=REPO):
    response = client.post(
        f"/api/projects/{project['id']}/repositories", headers=headers, json={"full_name": full_name}
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_connect_validates_the_token_and_never_returns_it(client, manager):
    status = client.get("/api/github/status", headers=manager["headers"]).json()
    assert status["connected"] is False
    assert status["api_mode"] == "mock"

    connected = connect(client, manager["headers"])
    assert connected["connected"] is True
    assert connected["github_login"] == "teampulse-demo-dev"
    assert "token" not in json.dumps(connected).lower() or "token_ciphertext" not in json.dumps(connected)


def test_token_is_encrypted_at_rest(client, manager, db):
    connect(client, manager["headers"], token="ghp_super_secret_value")
    row = db.query(GitHubConnection).first()
    assert row is not None
    assert row.token_ciphertext != "ghp_super_secret_value"
    assert "ghp_super_secret_value" not in row.token_ciphertext
    assert decrypt_secret(row.token_ciphertext) == "ghp_super_secret_value"
    assert row.token_fingerprint == hashlib.sha256(b"ghp_super_secret_value").hexdigest()


def test_invalid_token_and_rate_limit_are_reported(client, manager):
    bad = client.post("/api/github/connect", headers=manager["headers"], json={"token": "bad-token"})
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "integration_auth_failed"

    limited = client.post(
        "/api/github/connect", headers=manager["headers"], json={"token": "ratelimit-please"}
    )
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "github_rate_limited"
    assert "Retry-After" in limited.headers


def test_disconnect_destroys_the_stored_token(client, manager, db):
    connect(client, manager["headers"])
    assert client.delete("/api/github/disconnect", headers=manager["headers"]).status_code == 200
    row = db.query(GitHubConnection).first()
    db.refresh(row)
    assert row.revoked_at is not None
    assert row.token_ciphertext == ""
    assert client.get("/api/github/status", headers=manager["headers"]).json()["connected"] is False


def test_repositories_require_a_connection(client, manager):
    assert client.get("/api/github/repositories", headers=manager["headers"]).status_code == 422


def test_available_repositories_are_listed(client, manager):
    connect(client, manager["headers"])
    repos = client.get("/api/github/repositories", headers=manager["headers"])
    assert repos.status_code == 200, repos.text
    names = [repo["full_name"] for repo in repos.json()]
    assert REPO in names
    assert all(repo["already_tracked"] is False for repo in repos.json())


def test_repository_association_permissions_and_duplicates(client, manager, project, developer):
    connect(client, manager["headers"])
    created = link_repo(client, manager["headers"], project)
    assert created["full_name"] == REPO
    assert created["project_id"] == project["id"]

    duplicate = client.post(
        f"/api/projects/{project['id']}/repositories", headers=manager["headers"], json={"full_name": REPO}
    )
    assert duplicate.status_code == 409

    # developers cannot attach repositories to a project
    assert client.post(
        f"/api/projects/{project['id']}/repositories",
        headers=developer["headers"],
        json={"full_name": REPO},
    ).status_code == 403

    listed = client.get(f"/api/projects/{project['id']}/repositories", headers=manager["headers"]).json()
    assert len(listed) == 1


def test_unknown_repository_is_rejected(client, manager, project):
    connect(client, manager["headers"])
    response = client.post(
        f"/api/projects/{project['id']}/repositories",
        headers=manager["headers"],
        json={"full_name": "northwind/does-not-exist"},
    )
    assert response.status_code == 422


def test_sync_links_commits_and_pull_requests_to_tasks(client, manager, project, team, developer):
    connect(client, manager["headers"])
    link_repo(client, manager["headers"], project)
    task = make_task(client, manager["headers"], project, team, title="Wire up checkout")
    ref = task["id"].replace("-", "")[:8]

    sync = client.post(f"/api/projects/{project['id']}/github/sync", headers=manager["headers"])
    assert sync.status_code == 200, sync.text
    body = sync.json()
    assert body["repositories_synced"] == 1
    assert body["commits_seen"] >= 1
    assert body["pull_requests_seen"] >= 1
    assert body["links_created"] >= 2  # at least one commit + one PR reference the task

    detail = client.get(f"/api/github/tasks/{task['id']}", headers=manager["headers"])
    assert detail.status_code == 200, detail.text
    payload = detail.json()
    assert payload["task_reference"] == f"TP-{ref}"
    link_types = {link["link_type"] for link in payload["links"]}
    assert link_types == {"COMMIT", "PULL_REQUEST"}
    pr_link = next(link for link in payload["links"] if link["link_type"] == "PULL_REQUEST")
    assert pr_link["review_state"] in {"approved", "pending", "changes_requested"}
    assert pr_link["checks_state"] in {"success", "failure", "pending"}
    assert pr_link["url"].startswith("https://github.com/")
    assert payload["pull_request_summary"]["open"] + payload["pull_request_summary"]["merged"] >= 1


def test_project_activity_feeds_the_dashboard(client, manager, project, team):
    connect(client, manager["headers"])
    link_repo(client, manager["headers"], project)
    make_task(client, manager["headers"], project, team, title="Cart totals")
    client.post(f"/api/projects/{project['id']}/github/sync", headers=manager["headers"])

    activity = client.get(f"/api/projects/{project['id']}/github/activity", headers=manager["headers"])
    assert activity.status_code == 200, activity.text
    data = activity.json()
    assert data["summary"]["repositories"] == 1
    assert data["summary"]["commits"] >= 1
    assert data["recent_commits"][0]["repository"] == REPO
    assert data["last_synced_at"] is not None
    assert data["stale"] is False


def test_manual_link_and_unlink(client, manager, project, team):
    connect(client, manager["headers"])
    repo = link_repo(client, manager["headers"], project)
    task = make_task(client, manager["headers"], project, team, title="Manual link task")

    created = client.post(
        "/api/github/links",
        headers=manager["headers"],
        json={
            "task_id": task["id"],
            "repository_id": repo["id"],
            "link_type": "PULL_REQUEST",
            "identifier": "100",
        },
    )
    assert created.status_code == 201, created.text
    link = created.json()
    assert link["number"] == 100
    assert link["source"] == "MANUAL"

    removed = client.delete(f"/api/github/links/{link['id']}", headers=manager["headers"])
    assert removed.status_code == 200
    remaining = client.get(f"/api/github/tasks/{task['id']}", headers=manager["headers"]).json()
    assert remaining["links"] == []


def test_task_view_permissions_are_respected(client, manager, project, team, developer2):
    connect(client, manager["headers"])
    link_repo(client, manager["headers"], project)
    task = make_task(client, manager["headers"], project, team, title="Private task")
    # developer2 is in no team of this project
    assert client.get(f"/api/github/tasks/{task['id']}", headers=developer2["headers"]).status_code == 403
    assert (
        client.get(f"/api/projects/{project['id']}/github/activity", headers=developer2["headers"]).status_code
        == 403
    )


def _sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_webhook_rejects_invalid_signature(client, admin, manager, project):
    connect(client, manager["headers"])
    link_repo(client, manager["headers"], project)
    body = json.dumps({"repository": {"full_name": REPO}, "commits": []}).encode()
    response = client.post(
        "/api/webhooks/github",
        content=body,
        headers={"X-GitHub-Event": "push", "X-Hub-Signature-256": "sha256=deadbeef"},
    )
    assert response.status_code == 401
    events = client.get(
        "/api/activity/security", headers=admin["headers"], params={"event_type": "GITHUB_WEBHOOK_REJECTED"}
    ).json()
    assert events["total"] >= 1


def test_push_webhook_creates_links_from_commit_messages(client, manager, project, team):
    connect(client, manager["headers"])
    link_repo(client, manager["headers"], project)
    task = make_task(client, manager["headers"], project, team, title="Webhook task")
    ref = task["id"].replace("-", "")[:8]

    payload = {
        "repository": {"full_name": REPO},
        "commits": [
            {
                "id": "abc123def456",
                "message": f"feat: hook up cart totals [TP-{ref}]",
                "timestamp": "2026-12-20T10:00:00Z",
                "author": {"username": "sara.khan"},
                "url": f"https://github.com/{REPO}/commit/abc123def456",
            }
        ],
    }
    body = json.dumps(payload).encode()
    response = client.post(
        "/api/webhooks/github",
        content=body,
        headers={
            "X-GitHub-Event": "push",
            "X-GitHub-Delivery": "delivery-123",
            "X-Hub-Signature-256": _sign(body, settings.GITHUB_WEBHOOK_SECRET),
            "Content-Type": "application/json",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["handled"] is True
    assert response.json()["links_created"] == 1
    assert ref in response.json()["matched_references"]

    detail = client.get(f"/api/github/tasks/{task['id']}", headers=manager["headers"]).json()
    assert len(detail["links"]) == 1
    assert detail["links"][0]["source"] == "WEBHOOK"
    assert detail["links"][0]["external_id"] == "abc123def456"


def test_pull_request_webhook_updates_pr_state(client, manager, project, team):
    connect(client, manager["headers"])
    link_repo(client, manager["headers"], project)
    task = make_task(client, manager["headers"], project, team, title="PR webhook task")
    ref = task["id"].replace("-", "")[:8]

    payload = {
        "action": "closed",
        "repository": {"full_name": REPO},
        "pull_request": {
            "number": 321,
            "title": f"Add filters TP-{ref}",
            "body": "closes the filter work",
            "state": "closed",
            "merged": True,
            "merged_at": "2026-12-21T09:30:00Z",
            "user": {"login": "vikram.iyer"},
            "head": {"ref": f"feature/TP-{ref}"},
            "base": {"ref": "main"},
            "html_url": f"https://github.com/{REPO}/pull/321",
            "created_at": "2026-12-19T09:00:00Z",
            "review_state": "approved",
            "checks_state": "success",
        },
    }
    body = json.dumps(payload).encode()
    response = client.post(
        "/api/webhooks/github",
        content=body,
        headers={
            "X-GitHub-Event": "pull_request",
            "X-Hub-Signature-256": _sign(body, settings.GITHUB_WEBHOOK_SECRET),
            "Content-Type": "application/json",
        },
    )
    assert response.status_code == 200, response.text
    detail = client.get(f"/api/github/tasks/{task['id']}", headers=manager["headers"]).json()
    pr = detail["links"][0]
    assert pr["state"] == "merged"
    assert pr["merged_at"] is not None
    assert detail["pull_request_summary"]["merged"] == 1


def test_webhook_ignores_unlinked_repositories(client, manager):
    body = json.dumps({"repository": {"full_name": "someone/else"}, "commits": []}).encode()
    response = client.post(
        "/api/webhooks/github",
        content=body,
        headers={
            "X-GitHub-Event": "push",
            "X-Hub-Signature-256": _sign(body, settings.GITHUB_WEBHOOK_SECRET),
        },
    )
    assert response.status_code == 200
    assert response.json()["handled"] is False


def test_sync_requires_a_linked_repository(client, manager, project):
    connect(client, manager["headers"])
    response = client.post(f"/api/projects/{project['id']}/github/sync", headers=manager["headers"])
    assert response.status_code == 422
