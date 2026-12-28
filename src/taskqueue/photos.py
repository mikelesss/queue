"""Операции с файлами локальной учебной соцсети."""

import json
import re
import shutil
from pathlib import Path
from uuid import uuid4

from PIL import Image

PHOTOS = Path("photos")
TITLES = {
    "check": "Проверить файл",
    "store": "Сохранить фото",
    "info": "Прочитать размеры",
    "publish": "Опубликовать пост",
}


def receive_photo(content: bytes) -> str:
    """Сохранить загруженные байты во временной папке."""
    key = uuid4().hex
    folder = PHOTOS / key
    folder.mkdir(parents=True)
    (folder / "upload").write_bytes(content)
    return key


def process_photo(payload: str) -> None:
    """Выполнить один шаг загрузки по ключу и имени операции."""
    match = re.fullmatch(r"photo:([0-9a-f]{32}):(check|store|info|publish)", payload)
    if not match:
        raise ValueError("Неверное задание для фотографии")
    key, step = match.groups()
    folder = PHOTOS / key
    source = folder / "upload"
    info = folder / "info.json"
    if step == "check":
        with Image.open(source, formats=["JPEG", "PNG"]) as image:
            image.load()
    elif step == "store":
        shutil.copyfile(source, folder / "original")
    elif step == "info":
        with Image.open(source, formats=["JPEG", "PNG"]) as image:
            data = {
                "width": image.width,
                "height": image.height,
                "format": image.format,
            }
            info.write_text(json.dumps(data), encoding="utf8")
    else:
        if not (folder / "original").is_file() or not info.is_file():
            raise ValueError("Фото или данные о нём ещё не готовы")
        post = {
            "id": key,
            "image": "original",
            "details": json.loads(info.read_text(encoding="utf8")),
        }
        (folder / "post.json").write_text(json.dumps(post), encoding="utf8")
