import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session

from api.models.command import Command
from api.models.command_group_type import CommandGroupType
from api.models.command_type import CommandType
from api.models.device import Device
from api.models.device_type import DeviceType
from api.models.layout import MAX_COLUMNS, MAX_PAGES, MAX_ROWS
from api.models.remote_button import RemoteButton
from api.models.scene import Scene
from api.routers import devices, layout, scenes
from db_manager.db_manager import get_session

SAVED = {
    "version": 1,
    "pages": [{"id": "mine", "columns": 4, "rows": 2, "cells": [
        {"id": "ok", "type": "button", "x": 0, "y": 0, "w": 2, "h": 1, "config": {"command_id": 1, "label": "OK"}},
    ]}],
}


@pytest.fixture
def client(db_engine):
    with Session(db_engine) as session:
        device = Device(name="Player", type=DeviceType.PLAYER)
        device.commands = [Command(
            name="Up", button=RemoteButton.DIRECTION_UP, type=CommandType.BLUETOOTH,
            command_group=CommandGroupType.NAVIGATION, bt_action="KEY_UP",
        )]
        session.add(device)
        session.add(Scene(name="Movie", devices=[device]))
        session.commit()

    app = FastAPI()
    for module in (devices, scenes, layout):
        app.include_router(module.router)
    app.dependency_overrides[get_session] = lambda: Session(db_engine)
    return TestClient(app)


@pytest.fixture(params=["devices", "scenes"])
def path(request) -> str:
    return f"/{request.param}/1/layout"


@pytest.fixture(params=["devices", "scenes"])
def missing_path(request) -> str:
    return f"/{request.param}/99/layout"


def test_default_layout_is_generated_when_none_is_saved(client, path):
    body = client.get(path).json()

    assert body["is_default"] is True
    assert body["layout"]["pages"][0]["columns"] == 5
    dpad = body["layout"]["pages"][0]["cells"][0]
    assert dpad["type"] == "dpad" and dpad["config"] == {"up": {"command_id": 1}}


def test_saved_layout_is_returned_instead_of_the_default(client, path):
    saved = client.put(path, json=SAVED)
    fetched = client.get(path)

    assert saved.status_code == 200
    assert saved.json() == fetched.json()
    assert fetched.json()["is_default"] is False
    assert fetched.json()["layout"]["pages"][0]["cells"][0]["config"]["label"] == "OK"


def test_saving_again_replaces_the_layout(client, path):
    client.put(path, json=SAVED)
    other = {**SAVED, "pages": [{**SAVED["pages"][0], "columns": 6}]}

    assert client.put(path, json=other).json()["layout"]["pages"][0]["columns"] == 6
    assert client.get(path).json()["layout"]["pages"][0]["columns"] == 6


def test_a_saved_layout_that_is_no_longer_valid_falls_back_to_the_default(client, db_engine, path):
    with Session(db_engine) as session:
        for model in (Device, Scene):
            row = session.get(model, 1)
            row.layout = {"version": 1, "columns": 4, "pages": [{"id": "old", "rows": 2, "cells": []}]}
            session.add(row)
        session.commit()

    body = client.get(path).json()

    assert body["is_default"] is True
    assert body["layout"]["pages"][0]["columns"] == 5


def test_reset_discards_the_saved_layout_and_returns_the_default(client, path):
    client.put(path, json=SAVED)

    reset = client.delete(path)

    assert reset.status_code == 200
    assert reset.json()["is_default"] is True
    assert client.get(path).json()["is_default"] is True


def test_invalid_layouts_are_rejected_and_not_saved(client, path):
    overlapping = {**SAVED, "pages": [{"id": "p", "columns": 4, "rows": 2, "cells": [
        {"id": "a", "type": "button", "x": 0, "y": 0, "w": 1, "h": 1, "config": {}},
        {"id": "b", "type": "button", "x": 0, "y": 0, "w": 1, "h": 1, "config": {}},
    ]}]}

    assert client.put(path, json=overlapping).status_code == 422
    assert client.put(path, json={"pages": []}).status_code == 422
    assert client.get(path).json()["is_default"] is True


def test_unknown_resources_return_404(client, missing_path):
    assert client.get(missing_path).status_code == 404
    assert client.put(missing_path, json=SAVED).status_code == 404
    assert client.delete(missing_path).status_code == 404


def test_device_and_scene_layouts_are_independent(client):
    client.put("/devices/1/layout", json=SAVED)

    assert client.get("/scenes/1/layout").json()["is_default"] is True


def test_component_catalog_lists_types_and_limits(client):
    body = client.get("/layout/components").json()

    assert (body["max_columns"], body["max_rows"], body["max_pages"]) == (MAX_COLUMNS, MAX_ROWS, MAX_PAGES)
    by_type = {c["type"]: c for c in body["components"]}
    assert set(by_type) == {"button", "dpad", "rocker", "transport", "numpad", "colors"}
    assert by_type["dpad"] == {"type": "dpad", "min_w": 3, "min_h": 3, "max_w": 6, "max_h": 6}
    assert by_type["button"]["max_w"] is None
