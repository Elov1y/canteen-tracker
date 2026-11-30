from zoneinfo import ZoneInfo # zoneinfo — встроенный модуль Python, ZoneInfo — класс для часовых поясов.

from django.http import JsonResponse # создание http-ответа с данными в формате JSON
from django.utils import timezone # для работы со временем
from django.views.decorators.http import require_GET

from .models import Canteen, Menu

# сбор данных одной столовой для ответа API
def canteen_data(canteen):
    is_open = None

    # если расписание заполнено, проверяем день недели и местное время.
    # иначе is_open останется None
    if (
        canteen.working_days is not None
        and canteen.opens_at is not None
        and canteen.closes_at is not None
    ):
        now = timezone.localtime(timezone.now(), ZoneInfo(canteen.timezone))
        is_open = (
            now.isoweekday() in canteen.working_days
            and canteen.opens_at <= now.time() < canteen.closes_at
        )

    return {
        "id": canteen.id,
        "name": canteen.name,
        "building": canteen.building,
        "floor": canteen.floor,
        "landmark": canteen.landmark,
        "latitude": canteen.latitude,
        "longitude": canteen.longitude,
        "opening_hours": canteen.opening_hours,
        "is_open": is_open,
        "occupancy_status": "unknown",
        "last_report_at": None,
    }

@require_GET
def canteen_list(request):
    canteens = Canteen.objects.order_by("id")
    data = [canteen_data(canteen) for canteen in canteens]
    return JsonResponse(data, safe=False)

def canteen_not_found():
    return JsonResponse(
        {
            "error": {
                "code": "canteen_not_found",
                "message": "Точка питания не найдена.",
                "fields": {},
            }
        },
        status=404,
    )


@require_GET
def canteen_detail(request, canteen_id):
    canteen = Canteen.objects.filter(id=canteen_id).first()
    if canteen is None:
        return canteen_not_found()

    return JsonResponse(canteen_data(canteen))

# сбор данных одного блюда для json-ответа
def dish_data(dish):
    return {
        "id": dish.id,
        "canteen_id": dish.canteen_id,
        "name": dish.name,
        "category": dish.category,
        "price": f"{dish.price:.2f}",
        "portion_grams": float(dish.portion_grams) if dish.portion_grams is not None else None,
        "portion_ml": float(dish.portion_ml) if dish.portion_ml is not None else None,
        "calories": float(dish.calories) if dish.calories is not None else None,
        "calories_unit": dish.calories_unit,
        "description": dish.description,
        "available_from": dish.available_from.strftime("%H:%M") if dish.available_from else None,
        "available_until": dish.available_until.strftime("%H:%M") if dish.available_until else None,
        "is_available": dish.is_available,
    }


@require_GET
def canteen_menu(request, canteen_id):
    canteen = Canteen.objects.filter(id=canteen_id).first()
    if canteen is None:
        return canteen_not_found()

    menu = Menu.objects.filter(canteen=canteen).first()
    if menu is None:
        return JsonResponse({
            "id": None,
            "canteen_id": canteen.id,
            "valid_on": None,
            "updated_at": None,
            "dishes": [],
        })

    # проверка времеми предложения блюд по местному времени столовой.
    now = timezone.localtime(timezone.now(), ZoneInfo(canteen.timezone)).time()
    dishes = []

    for dish in menu.dishes.filter(canteen=canteen, is_available=True).order_by("id"):
        if dish.available_from is not None and now < dish.available_from:
            continue
        if dish.available_until is not None and now >= dish.available_until:
            continue
        dishes.append(dish_data(dish))

    return JsonResponse({
        "id": menu.id,
        "canteen_id": canteen.id,
        "valid_on": menu.valid_on,
        "updated_at": menu.updated_at,
        "dishes": dishes,
    })