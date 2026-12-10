import json

from django.conf import settings # для BASE_DIR
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction # для объединение изменений в одну операцию

from canteens.models import Canteen, Dish, Menu # подключение три модели из models.py


class Command(BaseCommand):
    help = "Загружает пилотные столовые и меню из docs/examples."

    @transaction.atomic
    def handle(self, *args, **options):
        examples_dir = settings.BASE_DIR.parent / "docs" / "examples"

        canteens = json.loads(
            (examples_dir / "canteens.json").read_text(encoding="utf-8")
        )

        for canteen_data in canteens:
            canteen_id = canteen_data["id"]
            # Django ищет точку питания по id. если находит, обновляет её с полями canteen_data
            Canteen.objects.update_or_create(
                id=canteen_id,
                defaults={field: value for field, value in canteen_data.items() if field != "id"},
            )
            filename = f"menu-{canteen_id}.json"
            menu_data = json.loads(
                (examples_dir / filename).read_text(encoding="utf-8"))
            if menu_data["canteen_id"] != canteen_id:
                raise CommandError(f"{filename}: меню относится к другой точке.")
            dishes = []

            for dish_data in menu_data["dishes"]:
                dish_id = dish_data.pop("id")
                # проверка: блюдо принадлежит той же точке, что и меню
                if dish_data["canteen_id"] != canteen_id:
                    raise CommandError(
                        f"{filename}: блюдо {dish_id} относится к другой точке."
                    )
                if Dish.objects.filter(id=dish_id).exclude(canteen_id=canteen_id).exists():
                    raise CommandError(
                        f"{filename}: номер блюда {dish_id} занят другой точкой."
                    )

                # Отсутствующие параметры означают, что в меню их не указали.
                for field in (
                    "portion_grams", "portion_ml", "calories", "calories_unit",
                    "description", "available_from", "available_until",
                ):
                    dish_data.setdefault(field, None)
                dish, _ = Dish.objects.update_or_create(id=dish_id, defaults=dish_data)
                dishes.append(dish)

            menu, _ = Menu.objects.update_or_create(
                canteen_id=canteen_id,
                defaults={
                    "valid_on": menu_data["valid_on"],
                },
            )
            menu.dishes.set(dishes) # запись в базу связи между меню и его блюдами
        self.stdout.write(self.style.SUCCESS("Пилотные данные загружены."))
