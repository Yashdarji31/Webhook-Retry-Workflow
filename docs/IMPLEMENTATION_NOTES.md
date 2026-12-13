# Implementation Notes – Webhook Retry Workflow

## 1. Objective

The objective of this project is to develop a standalone webhook automation prototype that handles event validation, payload transformation, simulated delivery failures, bounded retries, and human approval.

## 2. Architecture and Components

### Flask Application (`app.py`)
- Provides the web dashboard.
- Exposes REST API endpoints.
- Handles incoming requests and responses.
- Provides a health-check endpoint.

### Event Validator (`src/validator.py`)
- Checks whether the incoming event is a JSON object.
- Validates required fields: `event_id`, `event_type`, and `payload`.
- Rejects missing, empty, or incorrectly formatted values.
- Validates the simulated failure count.

### Workflow Engine (`src/workflow.py`)
- Coordinates the complete event-processing workflow.
- Checks for duplicate event IDs.
- Transforms the event payload.
- Executes mock delivery.
- Handles retry scheduling and execution logs.

### Mock Connector (`src/mock_connector.py`)
- Simulates successful and unsuccessful webhook responses.
- Uses the configured failure count to simulate temporary server errors.
- Does not send requests to real external services.

### Approval Module (`src/approval.py`)
- Creates human approval requests.
- Supports approval and rejection decisions.
- Prevents an existing approval decision from being overwritten by another request.
- Rejects repeated decisions.

## 3. Retry Mechanism

The application uses exponential backoff:

**Delay = Base Delay × 2^(Attempt − 1)**

The base delay is one second.

| Attempt | Result in Retry Schedule |
|---|---|
| 1 | Retry after 1 second |
| 2 | Retry after 2 seconds |
| 3 | Retry after 4 seconds |
| 4 | Stop retrying |

The workflow permits a maximum of four delivery attempts: one initial attempt and three retries.

## 4. Payload Transformation

After successful validation, the workflow adds a `processed` field to the payload.

Example:

Input:

```json
{
  "order_id": 101,
  "amount": 500
}
```

Transformed payload:

```json
{
  "order_id": 101,
  "amount": 500,
  "processed": true
}
```

## 5. Human Approval

The prototype includes separate approval request and decision endpoints.

- A new request begins with `pending` status.
- A human can approve or reject the request.
- Repeated requests do not overwrite an existing decision.
- Repeated decisions are rejected.

This is a simulated approval mechanism. It does not execute external actions or provide production-grade user authentication.

## 6. Error Handling

The application handles:
- Invalid JSON requests
- Missing required event fields
- Invalid event identifiers
- Invalid payload formats
- Duplicate events
- Temporary mock delivery failures
- Exhausted retry attempts
- Missing approval requests
- Repeated approval decisions

## 7. Testing

Automated tests are implemented using Pytest.

The verified test result during development was:

**13 tests passed.**

The test suite covers workflow execution, validation, retry behavior, duplicate detection, and approval handling.

## 8. Data Storage and Limitations

The prototype uses in-memory Python data structures for processed event IDs and approval decisions.

Consequently:
- Data is cleared when the application restarts.
- State is not shared across multiple application workers.
- Persistent database storage is not implemented.

These limitations are acceptable for this demonstration prototype but would need to be addressed before production use.

## 9. Conclusion

The Webhook Retry Workflow demonstrates a structured approach to webhook event processing with validation, payload transformation, duplicate detection, bounded exponential backoff, mock delivery, human approval, and automated testing.

The prototype was developed using Python and Flask as part of the CREARE MIND internship assignment.