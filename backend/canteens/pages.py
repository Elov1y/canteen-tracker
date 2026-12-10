from urllib.parse import urlencode

from django.shortcuts import render
from django.views.decorators.http import require_safe

from .queue import queue_voter


PULSE_MAP_URL = "https://pulse.mirea.ru/services/maps"
PULSE_CAMPUS_ID = "019f9340-d2cc-7c8a-8472-2cbcc2dd3de3"

# Room IDs, where present, come from the "Столовая" filter in Pulse.
# The buffet in building И uses the position marked on the floor plan.
MAP_PLACES = (
    {
        "id": 1, "floor": 2, "label": "Верхний UNIfood", "x": 633, "y": 278,
        "landmark": "В главном холле, напротив гардероба",
        "room": "019d2f38-e7c7-7916-93e9-22524db94331",
    },
    {
        "id": 2, "floor": 2, "label": "Левый буфет", "x": 560, "y": 233,
        "landmark": "В коридоре слева от главного холла, если идти от входа",
        "room": "019d2f3f-be91-7194-96f1-099d96374551",
    },
    {
        "id": 3, "floor": 2, "label": "Правый буфет", "x": 635, "y": 235,
        "landmark": "В коридоре справа от главного холла, если идти от входа",
        "room": "019d2f3f-be91-74ac-8c21-ad971063736c",
    },
    {
        "id": 4, "floor": 1, "label": "Нижний UNIfood", "x": 613, "y": 233,
        "landmark": "У центральной лестницы",
        "room": "019d2f38-e7c6-74e6-97d3-004106c6e75e",
    },
    {
        "id": 5, "floor": 2, "label": "Пандасад", "x": 806, "y": 247,
        "landmark": "Корпус Б, точка с вывеской «Пандасад»",
        "room": "019d2e56-6a94-732f-b6d6-786a309ac87e",
    },
    {
        "id": 6, "floor": 1, "label": "Столовая около медпункта", "x": 733, "y": 254,
        "landmark": "Рядом с медпунктом на первом этаже",
        "room": "019d2f38-e7c7-77fe-9f3a-c7cc7c094c2f",
    },
    {
        "id": 7, "floor": 2, "label": "Столовая в корпусе В", "x": 697, "y": 209,
        "landmark": "Помещение В-314 в фильтре «Столовая» на втором этаже карты Пульса",
        "room": "019d2e6f-7b21-758a-9e7a-1a21bc63a0c0",
    },
    {
        "id": 8, "floor": 1, "label": "Буфет у КЗ", "x": 415, "y": 330,
        "landmark": "Корпус И, рядом с И-107, у прохода к Киберзоне",
    },
)


def pulse_url(room=None):
    query = {"campus": PULSE_CAMPUS_ID}
    if room:
        query["room"] = room
    return f"{PULSE_MAP_URL}?{urlencode(query)}"


@require_safe
def frontend(request, canteen_id=None):
    queue_voter(request)
    return render_frontend(request, canteen_id)


def render_frontend(request, canteen_id=None, *, static_site=False, pages_backend=""):
    places = [
        dict(place, pulse_url=pulse_url(place["room"]) if "room" in place else "")
        for place in MAP_PLACES
    ]
    return render(request, "index.html", {
        "canteen_id": canteen_id,
        "map_places": places,
        "map_url": pulse_url(),
        "static_site": static_site,
        "pages_backend": pages_backend,
        "pulse_room_url": next(
            (place["pulse_url"] for place in places if place["id"] == canteen_id), ""
        ),
    })
