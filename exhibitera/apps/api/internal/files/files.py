# Standard modules
from functools import lru_cache
import logging
import mimetypes
import os
import shutil
from typing import Annotated

# Third-party modules
from fastapi import APIRouter, Body, Depends, File, Form, Request, UploadFile
from starlette.background import BackgroundTasks
from fastapi.responses import FileResponse

# Exhibitera modules
import exhibitera.common.config as ex_config
import exhibitera.common.files as ex_files
from exhibitera.common.caching import file_response
import exhibitera.apps.config as apps_config
import exhibitera.apps.features.files as apps_files
import exhibitera.apps.features.tiles as apps_tiles
import exhibitera.apps.features.utilities as apps_utilities

router = APIRouter()

@lru_cache()
def get_config():
    return apps_config


@router.get('/files/{filename}/videoDetails')
async def get_video_details(filename: str):
    """Return a dictionary of useful information about a video file in the content directory."""

    if not ex_files.filename_safe(filename):
        return {"success": False, "details": "unsafe_filename"}

    success, details = apps_files.get_video_file_details(filename)
    return {"success": success, "details": details}


@router.post('/files/{filename}/convertVideoToFrames')
async def convert_video_to_frames(filename: str,
                                  file_type: str = Body(description='The output filetype to use.', default='jpg', embed=True)):
    """Convert the given file to a set of frames."""

    if not ex_files.filename_safe(filename):
        return {"success": False, "reason": "unsafe_filename"}

    success = apps_files.convert_video_to_frames(filename, file_type)

    return {"success": success}


@router.post('/files/thumbnailVideoFromFrames')
async def create_thumbnail_video_from_frames(
        filename: str = Body(description='The name of the output file, without an extension.'),
        frames: list[str] = Body(description='A list of the files to include'),
        duration: float = Body(description='The length of the output video in seconds.', default=5)):
    """Create a video thumbnail out of the given files."""

    if not ex_files.filename_safe(filename):
        return {"success": False, "reason": "Invalid character in filename"}

    success = apps_files.create_definition_thumbnail_video_from_frames(frames, filename, duration)
    return {"success": success}


@router.get('/files/{filename}/thumbnail')
@router.get('/files/{filename}/thumbnail/{width}')
def get_v2_thumbnail(request: Request, filename: str, width: str = "400", force_image: bool = False):
    """

    :param force_image: Always return a png thumbnail, even for videos
    :param filename: The name of a file in the content directory
    :param width: The width of the file to be returned
    :return: Image or video data for the requested thumbnail
    """

    thumbnail_path, mimetype = apps_files.get_thumbnail(filename, width=width, force_image=force_image)
    if thumbnail_path is None or not os.path.exists(thumbnail_path):
        return FileResponse(ex_files.get_path(["_static", "icons", "document_missing.svg"]))
    if mimetype == "model":
        # Make browsers check each time, or they could keep using the icon after there is a picture of the model
        response = file_response(request, thumbnail_path, mimetypes.guess_type(thumbnail_path)[0])
        response.headers["cache-control"] = "no-cache"
        return response
    return FileResponse(thumbnail_path)


@router.get('/files/{filename}/hasThumbnail')
def has_model_thumbnail(filename: str):
    """Return whether there is a picture of the given 3D model. If not, its thumbnail is an icon."""

    if not ex_files.filename_safe(filename):
        return {"success": False, "reason": "unsafe_filename"}

    return {"success": True, "has_thumbnail": apps_files.has_model_thumbnail(filename)}


@router.post('/files/{filename}/thumbnail')
def save_model_thumbnail(filename: str, file: UploadFile = File(description="A PNG picture of the model")):
    """Save a picture of a 3D model as its thumbnail. Pages make these, since Apps can't draw models itself."""

    if not ex_files.filename_safe(filename):
        return {"success": False, "reason": "unsafe_filename"}

    success, reason = apps_files.save_model_thumbnail(filename, file.file.read())
    return {"success": success, "reason": reason}


@router.get('/files/{filename}/tiles')
def get_tiles(filename: str):
    """Return how to show an image that may be too large for a page to load. See tiles.get_status()."""

    if not ex_files.filename_safe(filename):
        return {"success": False, "reason": "unsafe_filename"}

    return {"success": True, **apps_tiles.get_status(filename)}


@router.post('/files/uploadThumbnail')
def upload_thumbnail(files: list[UploadFile] = File(),
                     config: apps_config = Depends(get_config)):
    """Save uploaded files as thumbnails, formatting them appropriately."""

    for file in files:
        filename = file.filename

        if not ex_files.filename_safe(filename):
            continue

        temp_path = ex_files.get_path(["content", filename], user_file=True)
        with ex_config.binary_file_lock:
            # First write the file to content
            try:
                with open(temp_path, 'wb') as out_file:
                    shutil.copyfileobj(file.file, out_file)
            finally:
                file.file.close()
            # Next, generate a thumbnail
            apps_files.create_definition_thumbnail(filename)
            # Finally, delete the source file
            os.remove(temp_path)
    return {"success": True}


@router.post('/files/createZip')
def create_zip(background_tasks: BackgroundTasks,
               files: list[str] = Body(
                   description="A list of the files to be zipped. Files must be in the content directory."),
               zip_filename: str = Body(description="The filename of the zip file to be created.")):
    """Create a ZIP file containing the given files."""

    if not ex_files.filename_safe(zip_filename) or not all(ex_files.filename_safe(x) for x in files):
        return {"success": False, "reason": "unsafe_filename"}

    zip_filename = ex_files.with_extension(zip_filename, 'zip')
    ex_files.create_zip(zip_filename, files)
    zip_path = ex_files.get_path(["temp", zip_filename], user_file=True)
    background_tasks.add_task(os.remove, zip_path)
    return FileResponse(zip_path, filename=zip_filename)


@router.post('/files/retrieve')
async def retrieve_file(file_url: Annotated[str, Body(description="The URL of the file to retrieve")],
                        path_list: Annotated[list[str], Body(description="A series of directories ending with the filename.")],
                        config: apps_config = Depends(get_config)):
    """Download the given file and save it to disk."""

    if not ex_files.path_safe(path_list):
        return {"success": False, "reason": "invalid_path"}
    if not ex_files.is_url(file_url):
        return {"success": False, "reason": "invalid_url"}

    path = ex_files.get_path(path_list, user_file=True)
    is_content = len(path_list) == 2 and path_list[0] == "content"
    if is_content:
        apps_tiles.cancel(path_list[1])
    success = ex_files.download_file(file_url, path)
    if is_content:
        apps_tiles.request(path_list[1])

    return {"success": success}


@router.post("/files/usage")
async def get_file_usage(files: list[str] = Body(description="The content files to look for", embed=True)):
    """Return the definitions that use each of the given files, so staff can be warned before deleting one."""

    return {"success": True, "usage": apps_files.find_file_uses(files)}


@router.post("/files/delete")
async def delete_file(file: str | list[str] = Body(description="The file(s) to delete", embed=True)):
    """Delete the specified file(s) from the content directory"""

    files = file if isinstance(file, list) else [file]
    if not all(ex_files.filename_safe(x) for x in files):
        return {"success": False, "reason": "unsafe_filename"}

    if isinstance(file, list):
        for entry in file:
            apps_files.delete_file(entry)
    else:
        apps_files.delete_file(file)

    return {"success": True}


@router.post("/files/{current_name}/rename")
async def rename_file(current_name: str,
                      new_name: str = Body(description="The new name of the file.", embed=True)):
    """Rename a file in the content directory."""

    if not ex_files.filename_safe(current_name) or not ex_files.filename_safe(new_name):
        return {"success": False, "reason": "unsafe_filename"}

    return apps_files.rename_file(current_name, new_name)



@router.post("/files/upload")
def upload_files(files: list[UploadFile] = File(),
                 path: list[str] = Form(default=['content']),
                 config: apps_config = Depends(get_config)):
    """Receive uploaded files and save them to disk.

    `path` should be a relative path from the Exhibitera Apps directory.
    """

    if not ex_files.path_safe(path):
        return {"success": False, "reason": "invalid_path"}

    skipped = []  # Files with names that aren't allowed
    for file in files:
        filename = file.filename

        if not ex_files.filename_safe(filename):
            logging.warning("upload_files: invalid filename: %s", filename)
            skipped.append(filename)
            continue

        path_with_filename = path.copy()
        path_with_filename.append(filename)

        file_path = ex_files.get_path(path_with_filename, user_file=True)
        replacing = os.path.exists(file_path)
        logging.info("Saving uploaded file to %s", file_path)
        if path == ['content']:
            apps_tiles.cancel(filename)
        with ex_config.binary_file_lock:
            try:
                with open(file_path, 'wb') as out_file:
                    shutil.copyfileobj(file.file, out_file)
            finally:
                file.file.close()

        # The old file's thumbnails would otherwise be kept
        if replacing and path == ['content']:
            apps_files.delete_thumbnails(filename)
        if path == ['content']:
            apps_tiles.request(filename)
    return {"success": True, "skipped": skipped}


@router.get("/files/availableContent")
async def get_available_content(config: apps_config = Depends(get_config)):
    """Return a list of all files in the content directory, plus some useful system info."""

    content, content_details = apps_files.get_all_directory_contents()
    static, static_details = apps_files.get_all_directory_contents('static')
    response = {"content": content,
                "content_details": content_details,
                "static": static,
                "static_details": static_details}

    return response

