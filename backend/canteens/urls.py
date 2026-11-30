from django.urls import path

from . import views

urlpatterns = [
    path("canteens", views.canteen_list, name="canteen-list"),
    path("canteens/<int:canteen_id>", views.canteen_detail, name="canteen-detail"),
    path("canteens/<int:canteen_id>/menu", views.canteen_menu, name="canteen-menu"),
]
