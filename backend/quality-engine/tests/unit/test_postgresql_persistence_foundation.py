from api_discovery.persistence.metadata import metadata


def test_metadata_contains_only_the_qep_verification_domain():
    expected = {
        "projects", "requirements", "requirement_versions", "verification_tasks",
        "verification_runs", "verification_task_events", "verification_reports",
        "verification_evidence", "human_decisions", "verification_dispatch_outbox",
    }
    assert set(metadata.tables) == expected
