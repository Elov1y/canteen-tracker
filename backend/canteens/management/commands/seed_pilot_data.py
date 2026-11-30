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
            canteen_id = canteen_data.pop("id")
            # Django ищет точку питания по id. если находит, обновляет её с полями canteen_data
            Canteen.objects.update_or_create(id=canteen_id, defaults=canteen_data)

        for filename in ("menu-1.json", "menu-2.json", "menu-3.json"):
            menu_data = json.loads(
                (examples_dir / filename).read_text(encoding="utf-8"))
            canteen_id = menu_data["canteen_id"]
            dishes = []

            for dish_data in menu_data["dishes"]:
                dish_id = dish_data.pop("id")
                # проверка: блюдо принадлежит той же точке, что и меню
                if dish_data["canteen_id"] != canteen_id:
                    raise CommandError(
                        f"{filename}: блюдо {dish_id} относится к другой точке."
                    )
                # сохранения блюда и добавление его в список позиций меню
                dish, _ = Dish.objects.update_or_create(id=dish_id, defaults=dish_data)
                dishes.append(dish)

            menu, _ = Menu.objects.update_or_create(
                id=menu_data["id"],
                defaults={
                    "canteen_id": canteen_id,
                    "valid_on": menu_data["valid_on"],
                },
            )
            menu.dishes.set(dishes) # запись в базу связи между меню и его блюдами
        self.stdout.write(self.style.SUCCESS("Пилотные данные загружены."))