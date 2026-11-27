from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth_security import hash_password
from app.config import get_settings
from app.database import Base, get_db
from app.main import app
from app.models import Ticket, TicketCategory, TicketPriority, TicketStatus, User


ORIGIN = "http://localhost:5173"


@pytest.fixture
def feedback_env():
    engine = create_engine("sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine)

    def override_get_db():
        with session_factory() as db:
            yield db

    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client, session_factory
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        Base.metadata.drop_all(engine)
        engine.dispose()


def make_account(session_factory, identity: str, role: str = "user") -> User:
    with session_factory() as db:
        user = User(login_identity=identity, password_hash=hash_password("isolated test password"), role=role)
        db.add(user)
        db.commit()
        db.refresh(user)
        return user


def make_ticket(session_factory, owner: User, status: TicketStatus, resolution: str | None) -> Ticket:
    with session_factory() as db:
        ticket = Ticket(
            title="Resolved Wi-Fi support request",
            description="The laptop could not connect to the approved Wi-Fi network.",
            category=TicketCategory.network,
            priority=TicketPriority.medium,
            status=status,
            owner=owner.login_identity,
            user_id=owner.id,
            resolution=resolution,
            resolved_at=datetime.now(timezone.utc) if status == TicketStatus.resolved else None,
        )
        db.add(ticket)
        db.commit()
        db.refresh(ticket)
        return ticket


def login(client: TestClient, identity: str, password: str = "isolated test password") -> None:
    csrf_response = client.get("/api/auth/csrf", headers={"Origin": ORIGIN})
    assert csrf_response.status_code == 200
    response = client.post(
        "/api/auth/login",
        json={"login_identity": identity, "password": password},
        headers={"Origin": ORIGIN, "X-CSRF-Token": csrf_response.json()["csrf_token"]},
    )
    assert response.status_code == 200


def feedback_headers(client: TestClient) -> dict[str, str]:
    settings = get_settings()
    csrf_token = client.cookies.get(settings.csrf_cookie_name)
    assert csrf_token
    return {"Origin": ORIGIN, "X-CSRF-Token": csrf_token}


def test_requester_can_submit_feedback_once_and_admin_can_read_it(feedback_env):
    client, session_factory = feedback_env
    requester = make_account(session_factory, "requester@example.edu")
    admin = make_account(session_factory, "admin@example.edu", "admin")
    ticket = make_ticket(session_factory, requester, TicketStatus.resolved, "Reconfigured the approved network profile and confirmed the user's connection.")

    login(client, requester.login_identity)
    submitted = client.post(
        f"/api/tickets/{ticket.id}/feedback",
        json={"rating": 5, "comment": "The steps were clear and the fix worked."},
        headers=feedback_headers(client),
    )
    assert submitted.status_code == 200
    assert submitted.json()["feedback_rating"] == 5
    assert submitted.json()["feedback_comment"] == "The steps were clear and the fix worked."
    assert submitted.json()["feedback_submitted_at"]

    duplicate = client.post(
        f"/api/tickets/{ticket.id}/feedback",
        json={"rating": 2},
        headers=feedback_headers(client),
    )
    assert duplicate.status_code == 409

    client.cookies.clear()
    login(client, admin.login_identity)
    admin_read = client.get(f"/api/tickets/{ticket.id}")
    assert admin_read.status_code == 200
    assert admin_read.json()["feedback_rating"] == 5
    assert admin_read.json()["feedback_comment"] == "The steps were clear and the fix worked."


def test_feedback_requires_resolved_ticket_and_ticket_ownership(feedback_env):
    client, session_factory = feedback_env
    requester = make_account(session_factory, "requester@example.edu")
    other_user = make_account(session_factory, "other@example.edu")
    open_ticket = make_ticket(session_factory, requester, TicketStatus.in_progress, None)
    other_ticket = make_ticket(session_factory, other_user, TicketStatus.resolved, "The admin applied and verified the fix for this request.")
    login(client, requester.login_identity)

    not_resolved = client.post(
        f"/api/tickets/{open_ticket.id}/feedback",
        json={"rating": 4},
        headers=feedback_headers(client),
    )
    assert not_resolved.status_code == 409

    not_owned = client.post(
        f"/api/tickets/{other_ticket.id}/feedback",
        json={"rating": 4},
        headers=feedback_headers(client),
    )
    assert not_owned.status_code == 404


def test_admin_cannot_submit_requester_feedback_and_rating_is_validated(feedback_env):
    client, session_factory = feedback_env
    requester = make_account(session_factory, "requester@example.edu")
    admin = make_account(session_factory, "admin@example.edu", "admin")
    ticket = make_ticket(session_factory, requester, TicketStatus.resolved, "The admin applied and verified the fix for this request.")
    login(client, admin.login_identity)

    forbidden = client.post(
        f"/api/tickets/{ticket.id}/feedback",
        json={"rating": 4},
        headers=feedback_headers(client),
    )
    assert forbidden.status_code == 403

    client.cookies.clear()
    login(client, requester.login_identity)
    invalid_rating = client.post(
        f"/api/tickets/{ticket.id}/feedback",
        json={"rating": 6},
        headers=feedback_headers(client),
    )
    assert invalid_rating.status_code == 422
