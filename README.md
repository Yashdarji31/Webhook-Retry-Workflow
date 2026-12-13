# Webhook Retry Workflow

An intelligent webhook automation prototype that validates incoming events, transforms payloads, simulates webhook delivery, and handles temporary failures using bounded exponential backoff retries.

## Project Overview

The Webhook Retry Workflow demonstrates how an automated system can reliably process webhook events while handling temporary delivery failures.

The application includes:
- Webhook event validation
- Payload transformation
- Duplicate event detection
- Mock webhook delivery
- Bounded retry mechanism
- Exponential backoff
- Human approval simulation
- Execution logs and status reporting
- Error handling for invalid and repeated events

## Technology Stack

- **Backend:** Python, Flask
- **Frontend:** HTML, CSS, JavaScript
- **Testing:** Pytest
- **Deployment:** Gunicorn, Render
- **Version Control:** Git and GitHub

## Workflow Architecture

1. **Webhook Input:** Accepts an incoming JSON event.
2. **Validation:** Checks required fields and input formats.
3. **Duplicate Detection:** Prevents previously processed events from being processed again during the current application runtime.
4. **Payload Transformation:** Adds processing metadata to the payload.
5. **Mock Delivery:** Simulates webhook delivery without contacting external services.
6. **Retry Handling:** Retries temporary failures using exponential backoff.
7. **Human Approval:** Provides simulated approval and rejection endpoints before any external action.
8. **Execution Logging:** Records workflow steps, attempts, and outcomes.

## Retry Strategy

The application uses bounded exponential backoff.

| Attempt | Delay Before Next Attempt |
|---|---:|
| 1 | 1 second |
| 2 | 2 seconds |
| 3 | 4 seconds |
| 4 | No further retry |

The system allows **one initial attempt and up to three retries**, resulting in a maximum of four delivery attempts.

## Project Structure

```text
Webhook-Retry-Workflow/
├── app.py
├── requirements.txt
├── README.md
├── .gitignore
├── src/
│   ├── __init__.py
│   ├── workflow.py
│   ├── validator.py
│   ├── mock_connector.py
│   └── approval.py
├── tests/
│   ├── test_workflow.py
│   └── test_approval.py
├── templates/
│   └── index.html
├── docs/
│   └── IMPLEMENTATION_NOTES.md
└── logs/
```

## Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/Webhook-Retry-Workflow.git
cd Webhook-Retry-Workflow
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

### 3. Activate the environment

**Windows PowerShell:**

```powershell
.venv\Scripts\Activate.ps1
```

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Run the application

```bash
python app.py
```

Open the application in your browser:

```text
http://127.0.0.1:5000
```

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/` | Opens the workflow dashboard |
| GET | `/health` | Checks application health |
| POST | `/run` | Executes the webhook workflow |
| POST | `/approval/request` | Creates a human approval request |
| POST | `/approval/decide` | Approves or rejects a request |

## Example Webhook Event

```json
{
  "event_id": "EVT-001",
  "event_type": "order.created",
  "payload": {
    "order_id": 101,
    "amount": 500
  },
  "failures_before_success": 2
}
```

The `failures_before_success` field simulates temporary delivery failures. Its accepted range is 0–5.

## Running Tests

Execute the automated test suite:

```bash
python -m pytest -v
```

The project includes tests for:
- Successful webhook delivery
- Retry and recovery behavior
- Maximum retry exhaustion
- Invalid event rejection
- Exponential backoff calculation
- Duplicate event detection
- Human approval and rejection
- Repeated approval decisions

## Important Prototype Limitations

- Webhook delivery uses a mock connector; no real external service is contacted.
- Approval is simulated and does not provide production authentication or authorization.
- Processed event IDs and approval decisions are stored in memory and are cleared when the application restarts.
- This prototype is intended for demonstration and learning, not production deployment.

## Deployment

The application can be deployed using a Python-compatible hosting platform such as Render with Gunicorn as the production server.

## Project Purpose

This project demonstrates reliable event processing, error handling, retry automation, and human-in-the-loop approval concepts using Python and Flask.

**Developed as part of the CREARE MIND internship assignment.**