"""Verify when Apps makes, keeps and removes the tiles of very large images.

Exhibits run unattended, so this has to look after itself: images that are already present get tiles when Apps starts,
changes are noticed, and an image that can't be cut up doesn't stop the others.
"""

# Standard modules
import json
import os
import subprocess
import sys
import time

# Third-party modules
from fastapi.testclient import TestClient
from PIL import Image
import psutil
import pytest

# Exhibitera modules
import exhibitera.apps.Apps as apps
import exhibitera.apps.config as apps_config
import exhibitera.apps.features.files as apps_files
import exhibitera.apps.features.tile_maker as tile_maker
import exhibitera.apps.features.tiles as apps_tiles
import exhibitera.common.config as ex_config


class Folder:
    """A temporary Apps folder, in which images over 600 pixels count as very large."""

    def __init__(self, path):
        self.path = path
        self.tiles = path / "thumbnails" / "tiles"

    def add(self, name="big.jpg", size=(900, 500), color="red"):
        Image.new("RGB", size, color).save(self.path / "content" / name)

    def start(self):
        apps_tiles.start()
        self.finish()

    @staticmethod
    def finish():
        """Wait until there is nothing left to do."""

        with apps_tiles._condition:
            assert apps_tiles._condition.wait_for(lambda: apps_tiles._ready and not apps_tiles._queue
                                                  and apps_tiles._job is None, 30)


@pytest.fixture
def folder(tmp_path, monkeypatch):
    for directory in ["content", "definitions", "thumbnails/v2", "thumbnails/definitions", "thumbnails/tiles"]:
        os.makedirs(tmp_path / directory)
    monkeypatch.setattr(ex_config, "application_path", str(tmp_path))
    monkeypatch.setattr(apps_config, "thumbnail_archive", None)
    monkeypatch.setitem(apps_config.defaults, "system", {})
    monkeypatch.setattr(apps_tiles, "LARGE_SIZE", 600)
    # Each test gets its own thread and queue
    monkeypatch.setattr(apps_tiles, "_thread", None)
    monkeypatch.setattr(apps_tiles, "_ready", False)
    monkeypatch.setattr(apps_tiles, "_queue", [])
    monkeypatch.setattr(apps_tiles, "_job", None)
    monkeypatch.setattr(apps_tiles, "_failed", {})
    yield Folder(tmp_path)
    apps_tiles.stop()


@pytest.fixture
def made(monkeypatch):
    """Record which images the tile maker is run for."""

    names = []
    real = apps_tiles._run_tile_maker

    def record(job, path, folder):
        names.append(job.filename)
        return real(job, path, folder)

    monkeypatch.setattr(apps_tiles, "_run_tile_maker", record)
    return names


def test_images_that_are_already_present_get_tiles(folder, made):
    folder.add("a.jpg")
    folder.add("small.jpg", (600, 400))
    folder.add("with spaces #1.png")
    (folder.path / "content" / "drawing.svg").write_text("<svg/>")
    (folder.path / "content" / "not an image.jpg").write_text("hello")

    folder.start()

    assert made == ["a.jpg", "with spaces #1.png"]
    info = apps_tiles.get_info("a.jpg")
    assert (info["width"], info["height"]) == (900, 500)
    assert os.path.exists(os.path.join(apps_tiles._get_folder("a.jpg"), "tiles", "10", "1_0.jpg"))
    path, width = apps_tiles.get_preview("a.jpg")
    assert os.path.exists(path) and width == 900
    assert apps_tiles.get_info("small.jpg") is None
    assert len(os.listdir(folder.tiles)) == 2  # No temporary folders are left


def test_tiles_are_kept_until_the_image_changes(folder, made):
    folder.add()
    folder.start()
    apps_tiles.request("big.jpg")
    folder.finish()
    assert made == ["big.jpg"]

    # Replaced without going through Apps
    folder.add(size=(800, 700))
    assert apps_tiles.get_info("big.jpg") is None
    apps_tiles.request("big.jpg")
    folder.finish()

    assert made == ["big.jpg", "big.jpg"]
    assert apps_tiles.get_info("big.jpg")["width"] == 800

    folder.add(size=(300, 300))
    apps_tiles.request("big.jpg")
    folder.finish()
    assert os.listdir(folder.tiles) == []


def test_starting_removes_leftovers(folder, made):
    folder.add("kept.jpg")
    folder.add("deleted.jpg")
    folder.start()
    apps_tiles.stop()
    os.remove(folder.path / "content" / "deleted.jpg")
    os.mkdir(folder.tiles / "temp-from-a-crash")
    os.mkdir(folder.tiles / "unknown")
    made.clear()

    folder.start()

    assert os.listdir(folder.tiles) == [os.path.basename(apps_tiles._get_folder("kept.jpg"))]
    assert made == []


def test_a_damaged_image_is_not_tried_again(folder, made):
    folder.add("damaged.jpg")
    path = folder.path / "content" / "damaged.jpg"
    path.write_bytes(path.read_bytes()[:-2000])
    folder.add("fine.jpg")

    folder.start()

    assert apps_tiles.get_info("damaged.jpg") is None
    assert apps_tiles.get_info("fine.jpg") is not None
    apps_tiles.request("damaged.jpg")
    folder.finish()
    assert made == ["damaged.jpg", "fine.jpg"]

    folder.add("damaged.jpg")
    apps_tiles.request("damaged.jpg")
    folder.finish()
    assert apps_tiles.get_info("damaged.jpg") is not None


@pytest.mark.parametrize("missing", ["memory", "disk"])
def test_waits_for_memory_and_disk_space(folder, made, monkeypatch, missing):
    folder.add()
    with monkeypatch.context() as patch:
        if missing == "memory":
            patch.setattr(tile_maker, "memory_needed", lambda image: psutil.virtual_memory().total * 2)
        else:
            patch.setattr(apps_tiles, "FREE_SPACE", 10 ** 18)
        folder.start()
    assert made == []

    apps_tiles.request("big.jpg")
    folder.finish()
    assert made == ["big.jpg"]


def test_one_failure_does_not_stop_the_rest(folder, monkeypatch):
    folder.add("a.jpg")
    folder.add("b.jpg")
    real = apps_tiles._run_tile_maker

    def fail_first(job, path, temp):
        if job.filename == "a.jpg":
            raise OSError("unexpected")
        return real(job, path, temp)

    monkeypatch.setattr(apps_tiles, "_run_tile_maker", fail_first)
    folder.start()

    assert apps_tiles.get_info("b.jpg") is not None


def test_file_operations(folder, made, monkeypatch):
    client = TestClient(apps.app)
    folder.start()

    def upload(name, size):
        folder.add("../source.jpg", size)
        with open(folder.path / "source.jpg", "rb") as f:
            assert client.post("/internal/files/upload", files={"files": (name, f)}).json()["success"] is True
        folder.finish()

    upload("photo.jpg", (900, 500))
    assert apps_tiles.get_info("photo.jpg")["width"] == 900
    upload("photo.jpg", (700, 500))
    assert apps_tiles.get_info("photo.jpg")["width"] == 700

    assert client.post("/internal/files/photo.jpg/rename", json={"new_name": "new.jpg"}).json()["success"] is True
    folder.finish()
    assert apps_tiles.get_info("photo.jpg") is None
    assert apps_tiles.get_info("new.jpg")["width"] == 700
    assert made == ["photo.jpg", "photo.jpg"]  # Renaming keeps the tiles

    assert client.post("/internal/files/delete", json={"file": "new.jpg"}).json()["success"] is True
    assert os.listdir(folder.tiles) == []

    # Hub copies files between computers this way
    def download(url, path):
        Image.new("RGB", (900, 900)).save(path)
        return True

    monkeypatch.setattr("exhibitera.common.files.download_file", download)
    client.post("/internal/files/retrieve", json={"file_url": "http://other.test/content/copied.jpg",
                                                  "path_list": ["content", "copied.jpg"]})
    folder.finish()
    assert apps_tiles.get_info("copied.jpg")["width"] == 900


def test_deleting_an_image_stops_its_tiles(folder, monkeypatch):
    folder.add()
    slow = folder.path / "slow.py"
    slow.write_text("import time; time.sleep(30)")
    monkeypatch.setattr(tile_maker, "__file__", str(slow))
    apps_tiles.start()
    with apps_tiles._condition:
        assert apps_tiles._condition.wait_for(lambda: apps_tiles._job and apps_tiles._job.process, 10)
        process = apps_tiles._job.process

    started = time.monotonic()
    apps_files.delete_file("big.jpg")

    assert process.poll() is not None
    assert time.monotonic() - started < 5
    folder.finish()
    assert os.listdir(folder.tiles) == []


def test_the_tile_maker_stops_when_apps_closes(tmp_path):
    # Without this, it would keep using a lot of memory after Apps closes
    code = "import sys, time; sys.path.insert(0, sys.argv[1]); import tile_maker; tile_maker.make_tiles = " \
           "lambda *_: time.sleep(30); tile_maker.main(['', ''])"
    process = subprocess.Popen([sys.executable, "-c", code, os.path.dirname(tile_maker.__file__)], stdin=subprocess.PIPE)
    with pytest.raises(subprocess.TimeoutExpired):
        process.wait(1.5)

    process.stdin.close()

    assert process.wait(5) == 1


def test_thumbnails_of_images_ffmpeg_cannot_read(folder, monkeypatch):
    folder.add("huge.png", (900, 500), "blue")
    folder.start()
    used = []
    real = apps_files._create_image_thumbnail

    def ffmpeg(image_path, *args):
        used.append(os.path.basename(image_path))
        if image_path.endswith("huge.png"):
            return  # Picture size is invalid
        real(image_path, *args)

    monkeypatch.setattr(apps_files, "_create_image_thumbnail", ffmpeg)
    client = TestClient(apps.app)

    for width in (300, 1200):  # Narrower and wider than the preview
        response = client.get(f"/internal/files/huge.png/thumbnail/{width}")
        assert response.headers["content-type"] == "image/png"
        with Image.open(apps_files.get_thumbnail("huge.png", width=width)[0]) as thumbnail:
            assert thumbnail.width == width
    assert used == ["preview.jpg", "huge.png", "preview.jpg"]


def test_a_thumbnail_waits_for_the_tiles(folder, monkeypatch):
    # An image that was added by hand while Apps was running
    folder.start()
    folder.add("huge.png")
    real = apps_files._create_image_thumbnail
    monkeypatch.setattr(apps_files, "_create_image_thumbnail",
                        lambda path, *args: None if path.endswith("huge.png") else real(path, *args))

    path, _ = apps_files.get_thumbnail("huge.png", width=300)

    assert os.path.exists(path)
    assert apps_tiles.get_info("huge.png") is not None


def test_animations_are_left_alone(folder, made):
    frames = [Image.new("RGB", (700, 100), color) for color in ("red", "blue")]
    frames[0].save(folder.path / "content" / "moving.webp", save_all=True, append_images=frames[1:])

    folder.start()

    assert made == []


def test_tiles_json_identifies_the_image(folder):
    folder.add()
    folder.start()

    with open(os.path.join(apps_tiles._get_folder("big.jpg"), "tiles.json"), encoding="UTF-8") as f:
        info = json.load(f)

    assert info["filename"] == "big.jpg"
    assert info["source"]["size"] == os.path.getsize(folder.path / "content" / "big.jpg")


def test_starting_apps_makes_tiles(folder, monkeypatch):
    folder.add()
    monkeypatch.setattr(apps, "_start_server", lambda port=None: None)

    apps.start_app(with_webview=False)
    folder.finish()

    assert apps_tiles.get_info("big.jpg") is not None


def test_pages_learn_how_to_show_an_image(folder, monkeypatch):
    client = TestClient(apps.app)

    def status(name):
        response = client.get(f"/internal/files/{name}/tiles").json()
        assert response.pop("success") is True
        return response

    folder.add("small.jpg", (600, 400))
    folder.start()
    folder.add("big.jpg")
    assert status("small.jpg") == {"status": "not_needed"}
    assert status("missing.jpg") == {"status": "not_needed"}
    # Added by hand, so this is the first that Apps knows of it
    assert status("big.jpg") == {"status": "pending", "width": 900, "height": 500}
    folder.finish()

    ready = status("big.jpg")
    assert (ready["status"], ready["width"], ready["height"], ready["format"]) == ("ready", 900, 500, "jpg")
    assert os.path.exists(folder.path / ready["url"].lstrip("/") / ready["preview"])
    assert os.path.exists(folder.path / ready["url"].lstrip("/") / "tiles" / "10" / "0_0.jpg")

    # Browsers must not reuse the old image's tiles
    folder.add("big.jpg", (900, 501))
    status("big.jpg")
    folder.finish()
    assert status("big.jpg")["version"] != ready["version"]


@pytest.mark.parametrize("problem", ["memory", "damaged", "unexpected"])
def test_pages_do_not_wait_for_tiles_that_cannot_be_made(folder, made, monkeypatch, problem):
    folder.add()
    path = folder.path / "content" / "big.jpg"
    with monkeypatch.context() as patch:
        if problem == "memory":
            patch.setattr(tile_maker, "memory_needed", lambda image: psutil.virtual_memory().total * 2)
        elif problem == "damaged":
            path.write_bytes(path.read_bytes()[:-2000])
        else:
            patch.setattr(apps_tiles, "_run_tile_maker", lambda *_: 1 / 0)
        folder.start()
        assert apps_tiles.get_status("big.jpg") == {"status": "unavailable", "width": 900, "height": 500}
        folder.finish()

    # A new version might work
    folder.add(size=(901, 500))
    assert apps_tiles.get_status("big.jpg")["status"] == "pending"
    folder.finish()
    assert apps_tiles.get_status("big.jpg")["status"] == "ready"


def test_unsafe_filenames_are_refused(folder):
    response = TestClient(apps.app).get("/internal/files/..%5Csecret.jpg/tiles").json()

    assert response == {"success": False, "reason": "unsafe_filename"}
