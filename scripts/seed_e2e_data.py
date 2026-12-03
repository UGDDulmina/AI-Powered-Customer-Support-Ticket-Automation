
import os
from pathlib import Path

from sqlalchemy.engine import make_url

from app.core.config import settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.customer import Customer
from app.models.support_agent import SupportAgent
from app.models.ticket import Ticket


def main():
    database_name = make_url(settings.DATABASE_URL).database

    if settings.APP_ENV != "testing":
        raise RuntimeError("E2E seeding requires APP_ENV=testing")

    if database_name != "ai_support_test_db":
        raise RuntimeError("Refusing to seed a non-test database")

    password = os.environ["TEST_AGENT_PASSWORD"]

    if len(password) < 12:
        raise RuntimeError("Test agent password must be at least 12 characters")

    email = "playwright-agent@example.com"

    with SessionLocal() as db:
        existing = db.query(SupportAgent).filter_by(email=email).first()

        if existing:
            raise RuntimeError("Playwright test agent already exists")

        customer = Customer(
            name="Playwright Customer",
            email="playwright-customer@example.com",
            phone="0771234567",
            is_active=True
        )

        agent = SupportAgent(
            name="Playwright Test Agent",
            email=email,
            password_hash=hash_password(password),
            role="agent",
            is_active=True
        )

        other_agent = SupportAgent(
            name="Another Test Agent",
            email="playwright-other-agent@example.com",
            password_hash=hash_password(password),
            role="agent",
            is_active=True
        )

        db.add_all([customer, agent, other_agent])
        db.flush()

        assigned_ticket = Ticket(
            customer_id=customer.id,
            subject="Playwright Assigned Ticket",
            description="Ticket for automated browser testing.",
            status="open",
            priority="medium",
            assigned_agent_id=agent.id
        )

        unassigned_ticket = Ticket(
            customer_id=customer.id,
            subject="Playwright Restricted Ticket",
            description="Ticket belonging to a different agent.",
            status="open",
            priority="medium",
            assigned_agent_id=other_agent.id
        )

        db.add_all([assigned_ticket, unassigned_ticket])
        db.flush()

        assigned_id = assigned_ticket.id
        unassigned_id = unassigned_ticket.id

        db.commit()

    values = {
        "TEST_AGENT_EMAIL": email,
        "TEST_TICKET_ID": str(assigned_id),
        "TEST_UNASSIGNED_TICKET_ID": str(unassigned_id)
    }

    github_env = os.getenv("GITHUB_ENV")

    if github_env:
        with Path(github_env).open("a", encoding="utf-8") as file:
            for key, value in values.items():
                file.write(f"{key}={value}\n")

    for key, value in values.items():
        print(f"{key}={value}")


if __name__ == "__main__":
    main()
