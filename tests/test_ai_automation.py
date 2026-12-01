from unittest.mock import patch

import pytest
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.models.ai_automation_job import AIAutomationJob
from app.models.ai_reply_suggestion import AIReplySuggestion
from app.services.ticket_automation_service import (
    process_ai_automation_job
)


FAKE_REPLY = (
    "Thank you for contacting support. "
    "We will help you resolve this issue."
)


@pytest.fixture
def automation_job(db_session, created_ticket):
    ticket_id = created_ticket["id"]

    job = db_session.scalars(
        select(AIAutomationJob)
        .where(AIAutomationJob.ticket_id == ticket_id)
    ).one()

    assert job.status == "pending"
    assert job.attempt_count == 0

    return job


@pytest.fixture
def worker_session_factory(db_session):
    db_session.commit()

    connection = db_session.connection()

    def create_worker_session():
        return Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            autoflush=False,
            expire_on_commit=False
        )

    with patch(
        "app.services.ticket_automation_service.SessionLocal",
        side_effect=create_worker_session
    ) as mock_factory:

        yield mock_factory


def count_suggestions(db_session, ticket_id=None):
    statement = select(
        func.count(AIReplySuggestion.id)
    )

    if ticket_id is not None:
        statement = statement.where(
            AIReplySuggestion.ticket_id == ticket_id
        )

    return db_session.scalar(statement)


def test_ai_automation_job_created(
    client,
    created_customer,
    admin_headers,
    db_session
):
    customer_id = created_customer["id"]

    with patch(
        "app.api.tickets.BackgroundTasks.add_task"
    ) as mock_add_task:

        response = client.post(
            "/api/v1/tickets",
            json={
                "customer_id": customer_id,
                "subject": "Unable to log in",
                "description": "I cannot access my account.",
                "priority": "medium"
            },
            headers=admin_headers
        )

    assert response.status_code == 201, response.text

    ticket_id = response.json()["id"]

    job = db_session.scalars(
        select(AIAutomationJob)
        .where(AIAutomationJob.ticket_id == ticket_id)
    ).one()

    assert job.ticket_id == ticket_id
    assert job.status == "pending"
    assert job.attempt_count == 0
    assert job.error_message is None

    mock_add_task.assert_called_once_with(
        process_ai_automation_job,
        job.id
    )


def test_ai_automation_job_processes_successfully(
    automation_job,
    db_session,
    worker_session_factory
):
    job_id = automation_job.id
    ticket_id = automation_job.ticket_id

    with patch(
        "app.services.ticket_automation_service.generate_ticket_reply",
        return_value=FAKE_REPLY
    ) as mock_generate:

        process_ai_automation_job(job_id)

    db_session.expire_all()

    updated_job = db_session.get(
        AIAutomationJob,
        job_id
    )

    suggestion = db_session.scalars(
        select(AIReplySuggestion)
        .where(AIReplySuggestion.ticket_id == ticket_id)
    ).one()

    assert updated_job is not None
    assert updated_job.status == "completed"
    assert updated_job.attempt_count == 1
    assert updated_job.error_message is None
    assert updated_job.started_at is not None
    assert updated_job.completed_at is not None

    assert suggestion.ticket_id == ticket_id
    assert suggestion.status == "pending"
    assert suggestion.suggested_reply == FAKE_REPLY

    mock_generate.assert_called_once()
    worker_session_factory.assert_called_once()


def test_ai_automation_handles_ai_failure(
    automation_job,
    db_session,
    worker_session_factory
):
    job_id = automation_job.id
    ticket_id = automation_job.ticket_id

    suggestions_before = count_suggestions(
        db_session,
        ticket_id
    )

    with patch(
        "app.services.ticket_automation_service.generate_ticket_reply",
        side_effect=RuntimeError(
            "Simulated AI service failure"
        )
    ) as mock_generate:

        process_ai_automation_job(job_id)

    db_session.expire_all()

    updated_job = db_session.get(
        AIAutomationJob,
        job_id
    )

    suggestions_after = count_suggestions(
        db_session,
        ticket_id
    )

    assert updated_job is not None
    assert updated_job.status == "failed"
    assert updated_job.attempt_count == 1
    assert updated_job.error_message is not None

    assert suggestions_after == suggestions_before

    mock_generate.assert_called_once()


def test_ai_automation_increments_attempt_count(
    automation_job,
    db_session,
    worker_session_factory
):
    job_id = automation_job.id
    initial_attempt_count = automation_job.attempt_count

    with patch(
        "app.services.ticket_automation_service.generate_ticket_reply",
        side_effect=RuntimeError(
            "Simulated AI failure"
        )
    ) as mock_generate:

        process_ai_automation_job(job_id)

    db_session.expire_all()

    updated_job = db_session.get(
        AIAutomationJob,
        job_id
    )

    assert updated_job is not None

    assert updated_job.attempt_count == (
        initial_attempt_count + 1
    )

    mock_generate.assert_called_once()


def test_ai_automation_invalid_job_id(
    db_session,
    worker_session_factory
):
    invalid_job_id = -1

    suggestions_before = count_suggestions(
        db_session
    )

    with patch(
        "app.services.ticket_automation_service.generate_ticket_reply"
    ) as mock_generate:

        process_ai_automation_job(
            invalid_job_id
        )

    db_session.expire_all()

    suggestions_after = count_suggestions(
        db_session
    )

    assert suggestions_after == suggestions_before

    mock_generate.assert_not_called()


def test_completed_ai_automation_job_cannot_process_again(
    automation_job,
    db_session,
    worker_session_factory
):
    job_id = automation_job.id
    ticket_id = automation_job.ticket_id

    with patch(
        "app.services.ticket_automation_service.generate_ticket_reply",
        return_value=FAKE_REPLY
    ) as mock_generate:

        process_ai_automation_job(job_id)

        db_session.expire_all()

        completed_job = db_session.get(
            AIAutomationJob,
            job_id
        )

        assert completed_job.status == "completed"
        assert completed_job.attempt_count == 1

        suggestions_before = count_suggestions(
            db_session,
            ticket_id
        )

        process_ai_automation_job(job_id)

        db_session.expire_all()

        updated_job = db_session.get(
            AIAutomationJob,
            job_id
        )

        suggestions_after = count_suggestions(
            db_session,
            ticket_id
        )

        assert updated_job.status == "completed"
        assert updated_job.attempt_count == 1

        assert suggestions_before == 1
        assert suggestions_after == suggestions_before

        mock_generate.assert_called_once()