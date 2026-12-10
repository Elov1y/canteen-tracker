import json
from uuid import UUID
from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import OuterRef, Subquery
from django.http import JsonResponse # создание http-ответа с данными в формате JSON
from django.utils import timezone # для работы со временем
from django.views.decorators.http import require_GET, require_POST

from .models import Canteen, Menu, Report
from .queue import fresh_queue_votes, queue_status, queue_voter


def canteens_with_queue():
    latest = Report.objects.filter(canteen_id=OuterRef("pk")).order_by("-created_at", "-pk")
    return Canteen.objects.annotate(
        last_report_at=Subquery(latest.values("created_at")[:1]),
    )

# сбор данных одной столовой для ответа API
def canteen_data(canteen, now, votes):
    is_open = None

    # если расписание заполнено, проверяем день недели и местное время.
    # иначе is_open останется None
    if (
        canteen.working_days is not None
        and canteen.opens_at is not None
        and canteen.closes_at is not None
    ):
        local_now = timezone.localtime(now, ZoneInfo(canteen.timezone))
        is_open = (
            local_now.isoweekday() in canteen.working_days
            and canteen.opens_at <= local_now.time() < canteen.closes_at
        )

    status, vote_count = queue_status(votes)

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
        "occupancy_status": status,
        "fresh_report_count": vote_count,
        "last_report_at": canteen.last_report_at,
    }

@require_GET
@transaction.atomic
def canteen_list(request):
    now = timezone.now()
    canteens = list(canteens_with_queue().order_by("id"))
    votes = fresh_queue_votes([canteen.id for canteen in canteens], now)
    data = [canteen_data(canteen, now, votes[canteen.id]) for canteen in canteens]
    return JsonResponse(data, safe=False)

def api_error(code, message, status, fields=None):
    return JsonResponse(
        {"error": {"code": code, "message": message, "fields": fields or {}}},
        status=status,
    )


def canteen_not_found():
    return api_error("canteen_not_found", "Точка питания не найдена.", 404)


@require_GET
@transaction.atomic
def canteen_detail(request, canteen_id):
    now = timezone.now()
    canteen = canteens_with_queue().filter(id=canteen_id).first()
    if canteen is None:
        return canteen_not_found()

    votes = fresh_queue_votes([canteen.id], now)
    return JsonResponse(canteen_data(canteen, now, votes[canteen.id]))


@require_POST
def create_report(request, canteen_id):
    return save_report(request, canteen_id, queue_voter(request))


def save_report(request, canteen_id, voter_id):
    if not Canteen.objects.filter(pk=canteen_id).exists():
        return canteen_not_found()

    try:
        payload = json.loads(request.body)
    except (ValueError, RecursionError):
        return api_error("invalid_json", "Некорректный формат JSON.", 400)
    if not isinstance(payload, dict):
        return api_error("invalid_json", "Некорректный формат JSON.", 400)

    errors = {}
    level = payload.get("level")
    if level not in Report.Level.values:
        errors["level"] = "Допустимые значения: low, medium, high."
    submission_id = payload.get("submission_id")
    try:
        submission_id = UUID(submission_id) if isinstance(submission_id, str) else None
    except ValueError:
        submission_id = None
    if submission_id is None:
        errors["submission_id"] = "Укажите корректный UUID."
    if errors:
        return api_error("validation_error", "Проверьте данные отметки.", 400, errors)

    report, created = Report.objects.get_or_create(
        submission_id=submission_id,
        defaults={"level": level, "canteen_id": canteen_id, "voter_id": voter_id},
    )
    if report.canteen_id != canteen_id or report.level != level:
        return api_error(
            "submission_conflict",
            "Идентификатор отправки уже использован с другими данными.",
            409,
        )
    return JsonResponse({
        "id": report.id,
        "canteen_id": report.canteen_id,
        "level": report.level,
        "submission_id": report.submission_id,
        "created_at": report.created_at,
    }, status=201 if created else 200)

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
    include_scheduled = request.GET.get("include_scheduled") == "1"
    dishes = []

    for dish in menu.dishes.filter(canteen=canteen, is_available=True).order_by("id"):
        if not include_scheduled:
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
