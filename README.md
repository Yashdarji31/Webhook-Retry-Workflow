# Webhook Retry Workflow

A Python-based webhook automation system that validates incoming events, transforms payloads, handles delivery failures through bounded exponential backoff, prevents duplicate processing, and supports human approval before execution.

## Overview

Webhook integrations can fail because of temporary network issues, unavailable services, or invalid payloads. Repeated delivery attempts without proper controls can also result in duplicate processing.

This project implements a structured webhook processing workflow with retry handling, event deduplication, logging, and human-in-the-loop approval.

## Key Features

- **Webhook API:** Receive and process JSON webhook events through Flask.
- **Payload Validation:** Validate required fields and reject invalid events.
- **Payload Transformation:** Standardize incoming webhook data before delivery.
- **Exponential Backoff:** Retry failed deliveries using bounded exponential delays.
- **Mock Connector:** Simulate successful and failed webhook delivery.
- **Event Deduplication:** Prevent successfully processed events from being processed again.
- **Human Approval:** Require approval or rejection before processing submitted events.
- **Failure Recovery:** Allow approved events with failed deliveries to be attempted again.
- **Application Logging:** Record processing activity and delivery outcomes.
- **Automated Testing:** Verify application behavior using Pytest.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.12 | Core programming language |
| Flask | REST API |
| Pytest | Automated testing |
| JSON | Webhook payload format |
| python-dotenv | Environment variable management |
| Git & GitHub | Version control |

## Workflow Architecture

```text
Incoming Webhook
       |
       v
JSON Payload Validation
       |
       v
Human Approval Request
       |
       v
Approval / Rejection
       |
       v
Approved Event Processing
       |
       v
Event Deduplication
       |
       v
Payload Transformation
       |
       v
Mock Webhook Connector
       |
       v
Delivery Successful?
      / \
    Yes  No
     |    |
     v    v
 Mark   Bounded Exponential
Processed   Backoff Retries
     |    |
     v    v
  Success / Failure Response
```

## Project Structure

Webhook-Retry-Workflow/
│
├── app.py
├── requirements.txt
├── README.md
│
├── src/
│   ├── __init__.py
│   ├── approval.py
│   ├── idempotency.py
│   ├── logger_config.py
│   ├── mock_connector.py
│   ├── retry_handler.py
│   ├── transformer.py
│   ├── validator.py
│   └── workflow.py
│
├── tests/
│   ├── test_app.py
│   ├── test_approval.py
│   ├── test_connector.py
│   ├── test_idempotency.py
│   ├── test_retry_handler.py
│   ├── test_transformer.py
│   ├── test_validator.py
│   └── test_workflow.py
│
├── docs/
│   └── IMPLEMENTATION_NOTES.md
│
├── templates/
│
└── logs/

## Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/Yashdarji31/Webhook-Retry-Workflow.git
cd Webhook-Retry-Workflow
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate it on Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Run the application

```bash
python app.py
```

The application runs locally at:

```text
http://127.0.0.1:5000
```

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | Application information |
| GET | `/health` | Health check |
| POST | `/webhook` | Submit a webhook for approval |
| POST | `/approval/request` | Create an approval request |
| POST | `/approval/decide` | Approve or reject an event |
| POST | `/approval/process` | Process an approved event |

### Example: Submit a Webhook

```http
POST /webhook
Content-Type: application/json
```

```json
{
  "event_id": "order-101",
  "event_type": "order.created",
  "data": {
    "order_id": "ORD-101",
    "amount": 1500
  }
}
```

A valid submission is placed into the approval workflow.

### Example: Approve an Event

```http
POST /approval/decide
Content-Type: application/json
```

```json
{
  "event_id": "order-101",
  "decision": "approve"
}
```

### Example: Process an Approved Event

```http
POST /approval/process
Content-Type: application/json
```

```json
{
  "event_id": "order-101"
}
```

## Retry Strategy

The application uses bounded exponential backoff to handle temporary delivery failures.

The delay increases exponentially after each failed attempt:

\[
Delay = BaseDelay \times 2^{Attempt}
\]

For example, with a base delay of 1 second, successive retry delays are 1, 2, and 4 seconds.

The maximum number of retries is configurable, preventing unlimited retry attempts.

For example, `max_retries=3` allows a maximum of four total delivery attempts: one initial attempt and three retries. The workflow stops when delivery succeeds or the retry limit is reached.

## Event Deduplication

Each webhook contains a unique event ID.

Successfully processed events are registered by the deduplication mechanism. If the same event is submitted again, the workflow prevents duplicate processing.

Failed deliveries are not marked as successfully processed, allowing recovery attempts.

## Human Approval

The approval workflow supports three important states:

- **Pending:** Waiting for a human decision.
- **Approved:** Authorized for processing.
- **Rejected:** Not authorized for processing.

After successful delivery, an approved event moves to the processed state.

## Running Tests

Run the complete test suite:

```bash
python -m pytest -v
```

The current development test run completed successfully:

**69 tests passed.**

The tests cover API endpoints, approval management, retry handling, validation, transformation, deduplication, connector behavior, and the complete webhook workflow.

## Current Limitations

- **Mock delivery:** The application simulates webhook delivery rather than connecting to real external services.
- **In-memory approval storage:** Approval records are lost when the application restarts.
- **In-memory deduplication:** Processed event tracking does not persist across application restarts.
- **Limited event support:** Currently, only `order.created` events are supported.
- **No authentication:** API endpoints do not currently implement authentication or authorization.
- **Development configuration:** Flask debug mode is enabled for local development and should be disabled in production.

## Future Improvements

- Integrate real external webhook services.
- Add persistent storage for event and approval records.
- Implement authentication and authorization.
- Add a dashboard for monitoring webhook activity.
- Introduce configurable retry policies.
- Add Docker-based deployment.
- Deploy the application to a cloud hosting platform.

## Author

**Yash Darji**

B.Tech Computer Science — Artificial Intelligence and Data Science

GitHub: [Yashdarji31](https://github.com/Yashdarji31)

---

*This project demonstrates backend API development, automation workflows, failure handling, retry strategies, event deduplication, and automated software testing using Python.*