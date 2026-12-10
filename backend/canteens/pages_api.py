from uuid import uuid4

from django.conf import settings
from django.core import signing
from django.http import HttpResponse, JsonResponse
from django.utils.cache import patch_vary_headers
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .views import api_error, save_report

TOKEN_SALT = "canteens.pages.voter"
TOKEN_MAX_AGE = 30 * 24 * 60 * 60


class PagesApiMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = request.headers.get("Origin")
        allowed = (
            settings.PAGES_ORIGIN and origin == settings.PAGES_ORIGIN
            and request.path.startswith("/api/")
        )
        if not allowed:
            return self.get_response(request)
        if request.method == "OPTIONS":
            response = HttpResponse(status=204)
            response["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            response["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
        else:
            response = self.get_response(request)
        response["Access-Control-Allow-Origin"] = origin
        patch_vary_headers(response, ["Origin"])
        return response


def allowed_page(request):
    return settings.PAGES_ORIGIN and request.headers.get("Origin") == settings.PAGES_ORIGIN


@require_GET
def issue_token(request):
    if not allowed_page(request):
        return api_error("origin_denied", "Источник запроса не разрешён.", 403)
    token = signing.dumps(str(uuid4()), salt=TOKEN_SALT)
    response = JsonResponse({"token": token})
    response["Cache-Control"] = "no-store"
    return response


@csrf_exempt
@require_POST
def create_pages_report(request, canteen_id):
    if not allowed_page(request):
        return api_error("origin_denied", "Источник запроса не разрешён.", 403)
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if scheme != "Bearer":
        return api_error("token_required", "Нужен токен анонимной сессии.", 401)
    try:
        voter_id = signing.loads(token, salt=TOKEN_SALT, max_age=TOKEN_MAX_AGE)
    except signing.BadSignature:
        return api_error("invalid_token", "Обновите анонимную сессию.", 401)
    return save_report(request, canteen_id, voter_id)
