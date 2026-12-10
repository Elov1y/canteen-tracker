import argparse
import json
import os
import secrets
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]


def build(output, prefix, pages_backend):
    sys.path.insert(0, str(ROOT / "backend"))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    os.environ.setdefault("DJANGO_SECRET_KEY", secrets.token_urlsafe(48))

    import django
    from django.conf import settings

    # Export from the published fixtures. Never read the local SQLite database.
    settings.DATABASES = {
        "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"},
    }
    settings.STATIC_URL = prefix + "static/"
    django.setup()

    from django.core.management import call_command
    from django.test import RequestFactory
    from django.urls import set_script_prefix

    from canteens.pages import render_frontend
    from canteens.views import canteen_list, canteen_menu

    call_command("migrate", interactive=False, verbosity=0)
    call_command("seed_pilot_data", verbosity=0)
    set_script_prefix(prefix)

    output.mkdir(parents=True, exist_ok=True)
    (output / ".nojekyll").touch()
    shutil.copytree(ROOT / "frontend" / "static", output / "static", dirs_exist_ok=True)
    request = RequestFactory()

    def write(path, content):
        destination = output / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)

    def page(identifier=None):
        html = render_frontend(
            request.get("/"), identifier, static_site=True, pages_backend=pages_backend,
        ).content
        return b"\n".join(line.rstrip() for line in html.splitlines()) + b"\n"

    write("index.html", page())
    catalog = json.loads(canteen_list(request.get("/api/canteens")).content)
    for canteen in catalog:
        canteen["is_open"] = None
        identifier = canteen["id"]
        write(f"canteens/{identifier}/index.html", page(identifier))
        write(f"api/canteens/{identifier}/detail.json", json.dumps(canteen, ensure_ascii=False).encode())
        menu = canteen_menu(request.get("/?include_scheduled=1"), identifier)
        write(f"api/canteens/{identifier}/menu.json", menu.content)
    write("api/canteens/list.json", json.dumps(catalog, ensure_ascii=False).encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Собрать сайт для GitHub Pages из примеров в репозитории.")
    parser.add_argument("output", type=Path)
    parser.add_argument("--prefix", default="/canteen-tracker/")
    parser.add_argument("--api-origin", default="")
    args = parser.parse_args()
    prefix = "/" + args.prefix.strip("/") + "/" if args.prefix.strip("/") else "/"
    api_origin = args.api_origin.rstrip("/")
    if api_origin:
        url = urlsplit(api_origin)
        if url.scheme != "https" or not url.hostname or url.username or url.path or url.query or url.fragment:
            parser.error("--api-origin должен содержать HTTPS-адрес сервера без пути.")
    build(args.output, prefix, api_origin)
