import json
import os
import time
from uuid import uuid4

import pytest

pytestmark = pytest.mark.integration


def test_forwards_to_real_inventory_service(app):
    app.config["INVENTORY_API_URL"] = os.getenv("TEST_INVENTORY_URL", "http://127.0.0.1:18080")
    client = app.test_client()
    title = "gateway-test-" + uuid4().hex
    response = client.post("/api/movies", json={"title": title, "description": "Integration test"})
    assert response.status_code == 201, response.data
    movie = response.json
    path = f"/api/movies/{movie['id']}"
    try:
        assert client.get(path).json == movie
        assert client.get("/api/movies", query_string={"title": title}).json == [movie]
        response = client.put(path, json={"description": "Updated"})
        assert response.status_code == 200
        assert client.get(path).json["description"] == "Updated"
    finally:
        assert client.delete(path).status_code == 200
    assert client.get(path).status_code == 404


def test_publishes_to_real_rabbitmq(app, broker):
    settings, channel = broker
    app.config.update(settings)
    order = {"user_id": 42, "number_of_items": 2, "total_amount": 30}
    response = app.test_client().post("/api/billing", json=order)
    assert response.status_code == 200
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        method, properties, body = channel.basic_get(queue=settings["RABBITMQ_QUEUE"])
        if method is not None:
            assert json.loads(body) == order
            assert properties.delivery_mode == 2
            channel.basic_ack(method.delivery_tag)
            return
        time.sleep(0.1)
    pytest.fail("Gateway returned success but no message arrived in RabbitMQ within 10 seconds")
