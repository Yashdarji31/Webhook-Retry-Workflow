# Implementation Notes — AUTO-049 Webhook Retry Workflow

## 1. Project Overview

The Webhook Retry Workflow is a standalone Python application developed for the CREARE MIND AUTO-049 assignment.

It receives webhook events through a Flask API, validates incoming JSON payloads, manages human approval, transforms valid events, and simulates delivery through a mock connector.

When delivery fails, the application uses bounded exponential backoff to retry the operation.

The project also implements event deduplication and application logging to improve reliability and traceability.

## 2. Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.12 | Application logic |
| Flask | REST API development |
| Pytest | Automated testing |
| JSON | Webhook payload format |
| python-dotenv | Environment configuration dependency |
| Git and GitHub | Version control |

## 3. Application Architecture

The application is organized into separate modules, each responsible for a specific part of the workflow.

### Main Components

- `app.py`: Defines Flask routes and coordinates webhook operations.
- `src/validator.py`: Validates incoming webhook payloads.
- `src/transformer.py`: Transforms validated payloads before delivery.
- `src/mock_connector.py`: Simulates webhook delivery and configurable failures.
- `src/retry_handler.py`: Implements retry execution using exponential backoff.
- `src/idempotency.py`: Prevents successfully processed events from being processed again.
- `src/approval.py`: Manages human approval requests and decisions.
- `src/workflow.py`: Coordinates the webhook processing workflow.
- `src/logger_config.py`: Configures application logging.
- `tests/`: Contains automated tests for the application and its components.

## 4. Webhook Processing Workflow

The application follows this general sequence:

1. Receive a webhook request.
2. Check the request content type and JSON structure.
3. Validate required event fields.
4. Create a human approval request.
5. Wait for an approval or rejection decision.
6. Process an approved event.
7. Check whether the event has already been successfully processed.
8. Transform the validated payload.
9. Send the transformed payload through the mock connector.
10. Retry failed deliveries using exponential backoff.
11. Record successful processing and return the result.

Rejected events are not processed through the delivery workflow.

## 5. Payload Validation

The validator checks that:

- The incoming payload is a JSON object.
- `event_id` is a non-empty string.
- `event_type` is a non-empty string.
- The supported event type is `order.created`.
- `data` is a non-empty JSON object.
- `order_id` is a non-empty string.
- `amount` is a positive numeric value.

Boolean values are not accepted as valid numeric amounts.

Invalid payloads are rejected before entering the processing workflow.

## 6. Exponential Backoff Retry Mechanism

The retry handler attempts webhook delivery through the configured connector.

If delivery fails, the application waits before attempting another delivery.

The exponential backoff formula is:

`Delay = Base Delay × 2^Attempt`

For a base delay of one second, the retry delays are:

| Retry | Delay |
|---|---:|
| First retry | 1 second |
| Second retry | 2 seconds |
| Third retry | 4 seconds |

The maximum retry count is configurable.

For example, `max_retries=3` allows four total delivery attempts: one initial attempt and three retries.

The retry handler stops when delivery succeeds or the configured retry limit is reached.

Invalid retry configuration is rejected.

## 7. Mock Connector

The project uses a mock connector instead of a real external webhook service.

It simulates successful and unsuccessful delivery attempts.

The `failures_before_success` configuration allows controlled failure scenarios to test retry behavior.

This makes it possible to verify retry handling without depending on an external service.

## 8. Event Deduplication

The idempotency component uses unique event IDs to identify previously processed events.

Successfully processed event IDs are tracked to prevent duplicate processing.

Failed deliveries are not registered as successfully processed, allowing approved events to be attempted again.

The current implementation uses in-memory tracking.

## 9. Human Approval Workflow

The approval component manages webhook authorization before execution.

The workflow supports these states:

- **Pending:** The event is waiting for a decision.
- **Approved:** The event is authorized for processing.
- **Rejected:** The event is not authorized for processing.
- **Processed:** The approved event has been delivered successfully.

The application provides separate API endpoints to create approval requests, record decisions, and process approved events.

An event cannot be processed through the approval processing endpoint unless it has been approved.

## 10. REST API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/` | Returns application information |
| GET | `/health` | Returns application health status |
| POST | `/webhook` | Validates and submits a webhook for approval |
| POST | `/approval/request` | Creates an approval request |
| POST | `/approval/decide` | Approves or rejects an event |
| POST | `/approval/process` | Processes an approved event |

The API uses JSON request and response bodies for webhook operations.

## 11. Logging and Error Handling

The application configures logging to record important workflow activities.

Logging helps track processing operations, delivery attempts, and outcomes.

The API also performs request validation and returns appropriate HTTP error responses for invalid requests, missing events, duplicate requests, and invalid approval states.

## 12. Automated Testing

The project uses Pytest to test individual modules and API behavior.

Test coverage includes:

- Flask application endpoints
- Webhook payload validation
- Payload transformation
- Mock connector behavior
- Retry configuration and execution
- Event deduplication
- Approval management
- Complete webhook workflow

**Previously verified test result: 69 tests passed.**

Run the test suite using:

```bash
python -m pytest -v
```

## 13. Current Limitations

The current implementation is a standalone demonstration and has the following limitations:

1. **Mock delivery:** No real external webhook service is connected.
2. **In-memory approval storage:** Approval records are lost when the application restarts.
3. **In-memory deduplication:** Processed event tracking is not persistent across restarts.
4. **Limited event support:** The validator currently supports `order.created`.
5. **No authentication:** API endpoints do not currently implement authentication or authorization.
6. **Local development configuration:** The Flask application currently runs with debug mode enabled for development.

These limitations are documented as opportunities for future development.

## 14. Future Improvements

Potential enhancements include:

- Persistent storage using PostgreSQL or MySQL.
- Integration with real external webhook services.
- API authentication and role-based authorization.
- Configurable retry policies and delivery timeouts.
- A monitoring dashboard for webhook activity.
- Docker-based deployment.
- Cloud deployment and production configuration.

## 15. Conclusion

The AUTO-049 Webhook Retry Workflow demonstrates practical backend development concepts, including REST API development, input validation, modular Python programming, exponential backoff, event deduplication, human approval, logging, and automated testing.

The implementation provides a foundation for developing more reliable and maintainable webhook automation systems.