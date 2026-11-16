from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlmodel import Session, SQLModel

from api.models.device import Device
from api.models.scene import Scene
from api.routers import devices, scenes
from db_manager.db_manager import get_session

LAYOUT = {"version": 1, "columns": 5, "pages": [{"id": "page-1", "rows": 1, "cells": []}]}
PREVIOUS_REVISION = "6ed74759fd50"


@pytest.mark.parametrize("model", [Device, Scene])
def test_layout_round_trips_through_the_database(db_engine, model):
    with Session(db_engine) as session:
        session.add(model(name="Thing", layout=LAYOUT))
        session.commit()

    with Session(db_engine) as session:
        assert session.get(model, 1).layout == LAYOUT


@pytest.mark.parametrize("model", [Device, Scene])
def test_layout_defaults_to_none(db_engine, model):
    with Session(db_engine) as session:
        session.add(model(name="Thing"))
        session.commit()

    with Session(db_engine) as session:
        assert session.get(model, 1).layout is None


def test_layout_is_not_part_of_device_or_scene_responses(db_engine):
    with Session(db_engine) as session:
        device = Device(name="TV", layout=LAYOUT)
        session.add(device)
        session.add(Scene(name="Movie", devices=[device], layout=LAYOUT))
        session.commit()

    app = FastAPI()
    app.include_router(devices.router)
    app.include_router(scenes.router)
    app.dependency_overrides[get_session] = lambda: Session(db_engine)
    client = TestClient(app)

    scene = client.get("/scenes/").json()[0]
    assert "layout" not in scene
    assert "layout" not in scene["devices"][0]
    assert "layout" not in client.get("/devices/").json()[0]


def test_migration_adds_and_removes_the_layout_columns(tmp_path):
    url = f"sqlite:///{tmp_path / 'migration.db'}"
    engine = create_engine(url)
    SQLModel.metadata.create_all(engine)

    config = Config(str(Path(__file__).parent.parent / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url)
    command.stamp(config, "head")

    with engine.begin() as connection:
        connection.execute(text("INSERT INTO device (name, type) VALUES ('TV', 'DISPLAY')"))

    command.downgrade(config, PREVIOUS_REVISION)
    for table in ("device", "scene"):
        assert "layout" not in {c["name"] for c in inspect(engine).get_columns(table)}

    command.upgrade(config, "head")
    for table in ("device", "scene"):
        assert "layout" in {c["name"] for c in inspect(engine).get_columns(table)}
    with engine.connect() as connection:
        assert connection.execute(text("SELECT name, layout FROM device")).one() == ("TV", None)
