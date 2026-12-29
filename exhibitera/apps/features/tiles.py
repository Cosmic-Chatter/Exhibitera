"""Keep tiles of the very large images in the content directory, so that they can be shown without loading all of them.

A background thread makes the tiles, one image at a time, by running tile_maker.py in its own process. When Apps
starts, it checks every image that is already in the content directory. After that, call request() when a file is added
or changed, cancel() before changing or removing one, and delete() or rename() afterwards.

Each image has a folder in thumbnails/tiles. Its tiles.json records which version of the image it was made from, so
that a replaced image is noticed. A folder is only put in place once it's complete. If an image can't be cut up, its
tiles.json holds the error, and the image isn't tried again until it changes.
"""

# Standard modules
import hashlib
import logging
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import time
from typing import Any
import uuid

# Third-party modules
from PIL import Image
import psutil

# Exhibitera modules
import exhibitera.common.files as ex_files
import exhibitera.apps.features.tile_maker as tile_maker
import exhibitera.apps.features.utilities as apps_utilities

LARGE_SIZE = 4096  # Images with more pixels than this on a side get tiles
VERSION = 1  # Increase this to replace every image's tiles
TIMEOUT = 3600  # The most seconds to spend on one image
FREE_SPACE = 1024 ** 3  # Bytes to leave free on the disk

TEMP_PREFIX = "temp-"


class _Job:
    """The image being worked on."""

    def __init__(self, filename: str):
        self.filename = filename
        self.cancelled = False
        self.process: subprocess.Popen | None = None


# Everything below may only be used while holding _condition, which is notified whenever it changes
_condition = threading.Condition()
_queue: list[str] = []
_job: _Job | None = None
_thread: threading.Thread | None = None
_ready = False  # Whether the images that were already here have been added to the queue
_failed: dict[str, dict[str, int] | None] = {}  # The version of each image that couldn't be cut up since Apps started


def start() -> None:
    """Start making tiles in the background, beginning with the images that are already here."""

    global _thread

    with _condition:
        if _thread is None:
            _thread = threading.Thread(target=_run, daemon=True, name="tiles")
            _thread.start()


def stop() -> None:
    """Stop making tiles."""

    global _ready, _thread

    with _condition:
        thread, _thread, _ready = _thread, None, False
        _queue.clear()
        if _job is not None:
            _job.cancelled = True
            if _job.process is not None:
                _job.process.kill()
        _condition.notify_all()
    if thread is not None:
        thread.join(10)


def request(filename: str) -> None:
    """Make tiles for the given content file before any others, if it's a very large image that doesn't have them."""

    if ex_files.get_mimetype(filename) != "image":
        return
    with _condition:
        if _job is not None and _job.filename == filename and not _job.cancelled:
            return
        if filename in _queue:
            _queue.remove(filename)
        _queue.insert(0, filename)
        _condition.notify_all()


def cancel(filename: str) -> None:
    """Stop making tiles for the given content file, so that it can be changed or removed.

    Windows doesn't allow removing a file while another process is reading it.
    """

    with _condition:
        if filename in _queue:
            _queue.remove(filename)
        if _job is not None and _job.filename == filename:
            _job.cancelled = True
            if _job.process is not None:
                _job.process.kill()
        _condition.notify_all()
    wait(filename, 10)


def wait(filename: str, timeout: float) -> None:
    """Wait until the given content file is no longer waiting for tiles, for at most timeout seconds."""

    with _condition:
        if _thread is not None:
            _condition.wait_for(lambda: filename not in _queue and (_job is None or _job.filename != filename), timeout)


def delete(filename: str) -> None:
    """Delete the tiles of the given content file."""

    shutil.rmtree(_get_folder(filename), ignore_errors=True)


def rename(old_name: str, new_name: str) -> None:
    """Keep the tiles of a content file that has been renamed."""

    info = _load_info(old_name)
    if info is None:
        request(new_name)  # It may have been waiting for tiles under its old name
        return

    delete(new_name)
    info["filename"] = new_name
    try:
        ex_files.write_json(info, os.path.join(_get_folder(old_name), "tiles.json"))
        os.rename(_get_folder(old_name), _get_folder(new_name))
    except OSError as e:
        logging.warning("tiles: could not keep the tiles of %s: %s", old_name, e)
        delete(old_name)
        request(new_name)


def is_large(filename: str) -> bool:
    """Return whether the given content file is an image that is large enough to need tiles."""

    return _get_large_size(filename) is not None


def get_status(filename: str) -> dict[str, Any]:
    """Describe how a page should show the given content file, and make its tiles next if they're missing.

    The status is one of:
    - not_needed: use the file itself
    - ready: use the tiles, which are at <url>/tiles/<level>/<column>_<row>.<format>
    - pending: the tiles are being made, so ask again soon
    - unavailable: the tiles can't be made, but the file is too large for a page to load
    """

    info = get_info(filename)
    if info is not None:
        # The version keeps browsers from reusing the tiles of an image that has been replaced
        return {"status": "ready", "url": f"/thumbnails/tiles/{os.path.basename(_get_folder(filename))}",
                "version": str(info["source"]["modified"]),
                **{key: info[key] for key in ("width", "height", "tile_size", "overlap", "format", "preview")}}

    size = _get_large_size(filename)
    if size is None:
        return {"status": "not_needed"}

    source = _get_source(filename)
    with _condition:
        possible = _thread is not None and _failed.get(filename) != source
    if possible:
        request(filename)
    return {"status": "pending" if possible else "unavailable", "width": size[0], "height": size[1]}


def get_info(filename: str) -> dict[str, Any] | None:
    """Return the description of the given content file's tiles, or None if it has none that are up to date."""

    info = _load_info(filename)
    if info is None or "error" in info or not _is_current(info, _get_source(filename)):
        return None
    return info


def get_preview(filename: str) -> tuple[str, int] | None:
    """Return the path and width of the smaller version of a very large image, or None if it isn't ready."""

    info = get_info(filename)
    if info is None:
        return None
    return os.path.join(_get_folder(filename), info["preview"]), info["preview_width"]


def _get_folder(filename: str) -> str:
    """Return the path to the folder for the given content file.

    Its name is a hash because filenames can include characters that don't work in a URL.
    """

    digest = hashlib.sha256(filename.encode("UTF-8")).hexdigest()[:32]
    return ex_files.get_path(["thumbnails", "tiles", digest], user_file=True)


def _get_source(filename: str) -> dict[str, int] | None:
    """Return what identifies the current version of the given content file, or None if it doesn't exist."""

    try:
        stat = os.stat(ex_files.get_path(["content", filename], user_file=True))
    except OSError:
        return None
    return {"size": stat.st_size, "modified": stat.st_mtime_ns}


def _load_info(filename: str) -> dict[str, Any] | None:
    info = ex_files.load_json(os.path.join(_get_folder(filename), "tiles.json"))
    return info if isinstance(info, dict) else None


def _get_large_size(filename: str) -> tuple[int, int] | None:
    """Return the width and height of an image that is large enough to need tiles, or None for any other file."""

    try:
        with Image.open(ex_files.get_path(["content", filename], user_file=True)) as image:
            # These formats are the ones that can be animated. Others with several images only show the first.
            animated = image.format in ("GIF", "PNG", "WEBP") and getattr(image, "is_animated", False)
            return image.size if max(image.size) > LARGE_SIZE and not animated else None
    except Exception:  # Damaged, or a format that Pillow doesn't read, such as SVG. Bad files raise all kinds of errors.
        return None


def _is_current(info: dict[str, Any], source: dict[str, int] | None) -> bool:
    return source is not None and info.get("source") == source and info.get("version") == VERSION


def _run() -> None:
    """Make the tiles that are asked for, until stop() is called."""

    global _job, _ready

    try:
        _add_existing_images()
    except Exception:  # Tiles for new images should still work
        logging.exception("tiles: could not check the existing images")

    with _condition:
        _ready = True
        _condition.notify_all()

    while True:
        with _condition:
            _condition.wait_for(lambda: len(_queue) > 0 or _thread is not threading.current_thread())
            if _thread is not threading.current_thread():
                return
            _job = job = _Job(_queue.pop(0))
        source = _get_source(job.filename)
        success = False
        try:
            success = _process(job)
        except Exception:  # Exhibits run unattended, so one bad image can't be allowed to stop the rest
            logging.exception("tiles: could not make tiles for %s", job.filename)
        finally:
            with _condition:
                if success or job.cancelled:
                    _failed.pop(job.filename, None)
                else:
                    _failed[job.filename] = source
                _job = None
                _condition.notify_all()


def _add_existing_images() -> None:
    """Remove leftover folders, then add every image in the content directory to the end of the queue."""

    root = ex_files.get_path(["thumbnails", "tiles"], user_file=True)
    for name in os.listdir(root):
        # Without a valid tiles.json, we can't tell whose tiles they are
        info = ex_files.load_json(os.path.join(root, name, "tiles.json"))
        filename = info.get("filename") if isinstance(info, dict) else None
        if name.startswith(TEMP_PREFIX) or not isinstance(filename, str) or _get_source(filename) is None:
            shutil.rmtree(os.path.join(root, name), ignore_errors=True)

    content = pathlib.Path(ex_files.get_path(["content"], user_file=True))
    images = [str(path.relative_to(content)) for path in sorted(content.rglob("*"))
              if not path.name.startswith(".") and ex_files.get_mimetype(path.name) == "image"]
    with _condition:
        _queue.extend(name for name in images if name not in _queue)


def _process(job: _Job) -> bool:
    """Make tiles for one image, if it needs them. Return False if it still needs them afterwards."""

    source = _get_source(job.filename)
    info = _load_info(job.filename)
    if source is None:
        return True
    if info is not None and _is_current(info, source):
        return "error" not in info
    if info is not None:
        delete(job.filename)  # The image has been replaced

    if not is_large(job.filename):
        return True
    path = ex_files.get_path(["content", job.filename], user_file=True)
    with Image.open(path) as image:
        width, height = image.size
        memory = tile_maker.memory_needed(image)

    # If there isn't enough of something, there may be the next time Apps starts
    root = ex_files.get_path(["thumbnails", "tiles"], user_file=True)
    if psutil.virtual_memory().available < memory:
        logging.warning("tiles: not enough free memory for %s, which needs %s", job.filename,
                        ex_files.convert_bytes_to_readable(memory))
        return False
    if shutil.disk_usage(root).free < width * height + FREE_SPACE:
        logging.warning("tiles: not enough free disk space for %s", job.filename)
        return False

    logging.info("tiles: starting %s (%s x %s)", job.filename, width, height)
    started = time.monotonic()
    temp_folder = os.path.join(root, TEMP_PREFIX + uuid.uuid4().hex)
    os.mkdir(temp_folder)
    try:
        info = _run_tile_maker(job, path, temp_folder)
        info.update({"filename": job.filename, "source": source, "version": VERSION})
        ex_files.write_json(info, os.path.join(temp_folder, "tiles.json"))

        with _condition:
            # Don't keep the tiles of an image that changed while we were working on it
            if _get_source(job.filename) != source:
                job.cancelled = True
            if not job.cancelled:
                delete(job.filename)
                os.rename(temp_folder, _get_folder(job.filename))
                if "error" in info:
                    logging.error("tiles: %s can't be cut into tiles: %s", job.filename, info["error"])
                else:
                    logging.info("tiles: finished %s in %.0f seconds", job.filename, time.monotonic() - started)
        return "error" not in info
    finally:
        shutil.rmtree(temp_folder, ignore_errors=True)


def _run_tile_maker(job: _Job, path: str, folder: str) -> dict[str, Any]:
    """Run tile_maker.py and return the description of the tiles, or of the error."""

    if getattr(sys, "frozen", False):
        command = [sys.executable, "--make-tiles"]  # See Exhibitera_Apps.py
    else:
        command = [sys.executable, "-I", os.path.abspath(tile_maker.__file__)]

    flags = apps_utilities.get_subprocess_flags()
    if sys.platform == "win32":
        flags |= subprocess.BELOW_NORMAL_PRIORITY_CLASS

    with _condition:
        if job.cancelled:
            return {"error": "cancelled"}
        # The tile maker stops if its standard input closes, which happens when Apps does
        job.process = subprocess.Popen(command + [path, folder], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL, creationflags=flags)
        _condition.notify_all()
    try:
        code = job.process.wait(TIMEOUT)
    except subprocess.TimeoutExpired:
        job.process.kill()
        job.process.wait()
        return {"error": "took too long"}
    finally:
        job.process.stdin.close()

    if code == 0:
        info = ex_files.load_json(os.path.join(folder, "info.json"))
        if isinstance(info, dict):
            return info
    message, success, _ = ex_files.get_text(os.path.join(folder, "error.txt"))
    return {"error": message if success and message else f"stopped with code {code}"}
