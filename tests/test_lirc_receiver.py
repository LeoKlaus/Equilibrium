import os
import struct
import threading
import time

import pytest

from ir_manager.lirc_device import LIRC_MODE2_PULSE, LIRC_MODE2_SPACE, LIRC_MODE2_TIMEOUT, LircReceiver


@pytest.fixture
def pipe_receiver():
    """A LircReceiver reading from a pipe instead of a /dev/lircX device."""
    read_fd, write_fd = os.pipe()
    receiver = object.__new__(LircReceiver)
    receiver._fd = read_fd
    receiver._lock = threading.Lock()
    yield receiver, write_fd
    os.close(read_fd)
    os.close(write_fd)


def _write(fd: int, *records: int) -> None:
    os.write(fd, struct.pack(f"{len(records)}I", *records))


def test_flush_discards_everything_buffered_before_it(pipe_receiver):
    receiver, write_fd = pipe_receiver
    _write(write_fd, LIRC_MODE2_PULSE | 9000, LIRC_MODE2_SPACE | 4500, LIRC_MODE2_PULSE | 560, LIRC_MODE2_TIMEOUT)

    receiver.flush()
    _write(write_fd, LIRC_MODE2_PULSE | 100, LIRC_MODE2_SPACE | 200, LIRC_MODE2_PULSE | 300, LIRC_MODE2_TIMEOUT)

    assert receiver.receive_code() == [100, 200, 300]


def test_flush_returns_straight_away_when_nothing_is_buffered(pipe_receiver):
    receiver, _ = pipe_receiver

    receiver.flush()


def test_a_cancelled_read_returns_empty_and_leaves_the_next_press_alone(pipe_receiver):
    receiver, write_fd = pipe_receiver
    cancel = threading.Event()
    results: list[list[int]] = []
    reader = threading.Thread(target=lambda: results.append(receiver.receive_code(cancel)))
    reader.start()
    time.sleep(0.05)

    cancel.set()
    reader.join(timeout=2)
    _write(write_fd, LIRC_MODE2_PULSE | 100, LIRC_MODE2_SPACE | 200, LIRC_MODE2_PULSE | 300, LIRC_MODE2_TIMEOUT)

    assert not reader.is_alive()
    assert results == [[]]
    assert receiver.receive_code() == [100, 200, 300]


def test_flush_waits_for_a_cancelled_read_to_finish(pipe_receiver):
    receiver, _write_fd = pipe_receiver
    cancel = threading.Event()
    reader = threading.Thread(target=receiver.receive_code, args=(cancel,))
    reader.start()
    time.sleep(0.05)

    cancel.set()
    receiver.flush()

    assert not reader.is_alive()
