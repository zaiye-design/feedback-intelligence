"""Health and error-contract tests."""

from __future__ import annotations


def test_health_ok(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "up"
    assert body["version"]


def test_openapi_docs_available(client):
    response = client.get("/api/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    for path in (
        "/api/health",
        "/api/stats/overview",
        "/api/feedback",
        "/api/feedback/{feedback_id}",
        "/api/import/preview",
        "/api/import/commit",
        "/api/import/batches",
    ):
        assert path in paths


def test_validation_error_shape(client):
    response = client.get("/api/feedback", params={"page": 0})
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert isinstance(body["error"]["details"], list)


def test_not_found_error_shape(client):
    response = client.get("/api/feedback/999999")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "feedback_not_found"


def test_batch_not_found(client):
    response = client.get("/api/import/batches/12345")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "batch_not_found"
