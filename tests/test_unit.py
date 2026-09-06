import json
from types import SimpleNamespace
from unittest.mock import Mock

import pika
import pytest
import requests

from app import billing_routes, inventory_routes

pytestmark = pytest.mark.unit
ORDER = {"user_id": 1, "number_of_items": 2, "total_amount": 30}


@pytest.mark.parametrize("method,path,status", [
    ("GET", "/api/movies", 200), ("POST", "/api/movies", 201),
    ("PUT", "/api/movies/7", 200), ("DELETE", "/api/movies/7", 404),
])
def test_forwards_inventory_request_and_response(client, monkeypatch, method, path, status):
    upstream = Mock(return_value=SimpleNamespace(
        content=b'{"result":"upstream"}', status_code=status,
        raw=SimpleNamespace(headers={"Content-Type": "application/json", "X-Upstream": "inventory"}),
    ))
    monkeypatch.setattr(inventory_routes.requests, "request", upstream)
    response = client.open(path + "?title=Alien", method=method, data=b'{"title":"Alien"}',
                           content_type="application/json", headers={"X-Request-ID": "test"})
    assert response.status_code == status
    assert response.data == b'{"result":"upstream"}'
    assert response.headers["X-Upstream"] == "inventory"
    sent = upstream.call_args.kwargs
    assert sent["method"] == method
    assert sent["url"] == "http://127.0.0.1:18080" + path
    assert sent["params"]["title"] == "Alien"
    assert sent["data"] == b'{"title":"Alien"}'
    assert sent["headers"]["X-Request-Id"] == "test"
    assert "Host" not in sent["headers"]
    assert sent["timeout"] > 0


@pytest.mark.parametrize("error", [requests.ConnectionError, requests.Timeout])
def test_inventory_failure_returns_503(client, monkeypatch, error):
    monkeypatch.setattr(inventory_routes.requests, "request", Mock(side_effect=error("unavailable")))
    response = client.get("/api/movies")
    assert response.status_code == 503
    assert response.json == {"error": "Inventory service is currently unavailable"}


@pytest.mark.parametrize("payload", [
    [], {}, {"user_id": 1}, {**ORDER, "user_id": None},
    {**ORDER, "number_of_items": "invalid"}, {**ORDER, "total_amount": {}},
])
def test_rejects_invalid_billing_payload_before_connecting(client, monkeypatch, payload):
    connect = Mock()
    monkeypatch.setattr(billing_routes.pika, "BlockingConnection", connect)
    response = client.post("/api/billing", json=payload)
    assert response.status_code == 400
    assert "error" in response.json
    connect.assert_not_called()


@pytest.mark.parametrize("content_type,body", [
    ("text/plain", "hello"), ("application/json", "{"),
])
def test_rejects_non_json_or_malformed_billing_body(client, content_type, body):
    assert client.post("/api/billing", data=body, content_type=content_type).status_code == 400


def test_publishes_billing_message_and_closes_connection(client, monkeypatch):
    connection = Mock()
    monkeypatch.setattr(billing_routes.pika, "BlockingConnection", Mock(return_value=connection))
    response = client.post("/api/billing", json=ORDER)
    assert response.status_code == 200
    published = connection.channel.return_value.basic_publish.call_args.kwargs
    assert json.loads(published["body"]) == ORDER
    assert published["routing_key"] == "unused_unit_test_queue"
    assert published["properties"].delivery_mode == 2
    connection.close.assert_called_once()


def test_broker_connection_failure_returns_500(client, monkeypatch):
    monkeypatch.setattr(billing_routes.pika, "BlockingConnection", Mock(side_effect=pika.exceptions.AMQPConnectionError))
    assert client.post("/api/billing", json=ORDER).status_code == 500


def test_publish_failure_closes_connection(client, monkeypatch):
    connection = Mock()
    connection.channel.return_value.basic_publish.side_effect = pika.exceptions.AMQPError("publish failed")
    monkeypatch.setattr(billing_routes.pika, "BlockingConnection", Mock(return_value=connection))
    response = client.post("/api/billing", json=ORDER)
    assert response.status_code == 500
    connection.close.assert_called_once()
