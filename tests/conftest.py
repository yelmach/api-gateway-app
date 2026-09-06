import os
import threading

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
def inventory_server():
    """Run a small HTTP service to exercise real gateway network forwarding."""
    from flask import Flask, jsonify, request
    from werkzeug.serving import make_server

    upstream = Flask("test_inventory")
    movies = {}
    next_id = 1

    @upstream.route("/api/movies", methods=["GET", "POST"])
    def movie_collection():
        nonlocal next_id
        if request.method == "POST":
            movie = {"id": next_id, **request.get_json()}
            movies[next_id] = movie
            next_id += 1
            return jsonify(movie), 201
        title = request.args.get("title", "").lower()
        return jsonify([
            movie for movie in movies.values() if title in movie["title"].lower()
        ])

    @upstream.route("/api/movies/<int:movie_id>", methods=["GET", "PUT", "DELETE"])
    def movie_item(movie_id):
        movie = movies.get(movie_id)
        if movie is None:
            return jsonify(error="Movie not found"), 404
        if request.method == "PUT":
            movie.update(request.get_json())
        elif request.method == "DELETE":
            del movies[movie_id]
            return jsonify(message="Movie deleted"), 200
        return jsonify(movie), 200

    server = make_server("127.0.0.1", 0, upstream)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join(timeout=5)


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
