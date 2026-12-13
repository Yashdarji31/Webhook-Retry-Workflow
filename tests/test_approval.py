
import pytest

from src.approval import (
    pending_approvals,
    request_approval,
    decide_approval,
)


@pytest.fixture(autouse=True)
def reset_approvals():
    pending_approvals.clear()


def test_request_approval():
    result = request_approval("EVT-101")

    assert result["approval_status"] == "pending"
    assert result["status"] == "pending"


def test_approve_request():
    request_approval("EVT-102")

    result = decide_approval("EVT-102", True)

    assert result["status"] == "approved"
    assert result["approval_status"] == "approved"


def test_reject_request():
    request_approval("EVT-103")

    result = decide_approval("EVT-103", False)

    assert result["status"] == "rejected"
    assert result["approval_status"] == "rejected"


def test_unknown_approval():
    result = decide_approval("EVT-UNKNOWN", True)

    assert result["status"] == "not_found"


def test_repeated_decision():
    request_approval("EVT-104")

    decide_approval("EVT-104", True)

    result = decide_approval("EVT-104", True)

    assert result["status"] == "already_decided"
    assert result["approval_status"] == "approved"


def test_duplicate_request_preserves_decision():
    request_approval("EVT-105")

    decide_approval("EVT-105", True)

    result = request_approval("EVT-105")

    assert result["status"] == "already_exists"
    assert result["approval_status"] == "approved"


def test_duplicate_pending_request():
    request_approval("EVT-106")

    result = request_approval("EVT-106")

    assert result["status"] == "already_exists"
    assert result["approval_status"] == "pending"
