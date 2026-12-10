from django.urls import path

from . import pages_api, views

urlpatterns = [
    path("canteens", views.canteen_list, name="canteen-list"),
    path("canteens/<int:canteen_id>", views.canteen_detail, name="canteen-detail"),
    path("canteens/<int:canteen_id>/menu", views.canteen_menu, name="canteen-menu"),
    path("canteens/<int:canteen_id>/reports", views.create_report, name="canteen-report"),
    path("public/session", pages_api.issue_token, name="pages-voter-session"),
    path("public/canteens/<int:canteen_id>/reports", pages_api.create_pages_report, name="pages-canteen-report"),
]
