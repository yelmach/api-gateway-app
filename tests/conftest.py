import os

os.environ.update({
    "PYTHON_DOTENV_DISABLED": "1",
    "GATEWAY_HOST": "127.0.0.1",
    "GATEWAY_PORT": "8080",
    "INVENTORY_API_URL": "http://127.0.0.1:18080",
    "RABBITMQ_HOST": "127.0.0.1",
    "RABBITMQ_PORT": "15673",
    "RABBITMQ_DEFAULT_USER": "test_user",
    "RABBITMQ_DEFAULT_PASS": "test_password",
    "RABBITMQ_QUEUE": "unused_unit_test_queue",
})

import pytest
from app import create_app

@pytest.fixture
def app():
    return create_app({"TESTING": True})


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def broker():
    from uuid import uuid4
    import pika

    settings = {
        "RABBITMQ_HOST": os.getenv("TEST_RABBITMQ_HOST", "127.0.0.1"),
        "RABBITMQ_PORT": int(os.getenv("TEST_RABBITMQ_PORT", "15673")),
        "RABBITMQ_USER": os.getenv("TEST_RABBITMQ_USER", "test_user"),
        "RABBITMQ_PASSWORD": os.getenv("TEST_RABBITMQ_PASSWORD", "test_password"),
        "RABBITMQ_QUEUE": "test_" + uuid4().hex,
    }
    connection = pika.BlockingConnection(pika.ConnectionParameters(
        host=settings["RABBITMQ_HOST"],
        port=settings["RABBITMQ_PORT"],
        credentials=pika.PlainCredentials(settings["RABBITMQ_USER"], settings["RABBITMQ_PASSWORD"]),
        socket_timeout=5,
        stack_timeout=10,
        blocked_connection_timeout=5,
    ))
    channel = connection.channel()
    channel.queue_declare(queue=settings["RABBITMQ_QUEUE"], durable=True)
    try:
        yield settings, channel
    finally:
        if channel.is_open:
            channel.queue_delete(queue=settings["RABBITMQ_QUEUE"])
        if connection.is_open:
            connection.close()
