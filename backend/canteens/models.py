from django.db import models

# точка питания
class Canteen(models.Model):
    # информация по точке: название, этаж и т.д.
    name = models.CharField(max_length=200)
    building = models.CharField(max_length=100)
    floor = models.CharField(max_length=30)
    landmark = models.TextField()
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    # определение сервером данные. открыта или закрыта точка
    opening_hours = models.CharField(max_length=200)
    working_days = models.JSONField(null=True, blank=True)
    opens_at = models.TimeField(null=True, blank=True)
    closes_at = models.TimeField(null=True, blank=True)
    timezone = models.CharField(max_length=64, default="Europe/Moscow")

# блюдо или напиток, относящийся к одной точке
class Dish(models.Model):
    class CaloriesUnit(models.TextChoices):
        PER_100G = "per_100g", "На 100 г"
        PER_PORTION = "per_portion", "На порцию"

    canteen = models.ForeignKey(
        Canteen, on_delete=models.CASCADE, related_name="dishes"
    )
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=100)
    # цена с двумя знаками после точки
    price = models.DecimalField(max_digits=8, decimal_places=2)
    # единицы измерения для блюд и напитков
    portion_grams = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True
    )
    portion_ml = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True
    )
    calories = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True
    )
    calories_unit = models.CharField(
        max_length=12, choices=CaloriesUnit.choices, null=True, blank=True
    )
    description = models.TextField(null=True, blank=True)
    available_from = models.TimeField(null=True, blank=True)
    available_until = models.TimeField(null=True, blank=True)
    # скрытие позиции из меню, сохраняя её в базе
    is_available = models.BooleanField(default=True)

# меню точки
class Menu(models.Model):
    canteen = models.OneToOneField(
        Canteen, on_delete=models.CASCADE, related_name="menu"
    )
    # хранение связей с блюдами, включёнными в меню
    dishes = models.ManyToManyField(Dish, blank=True, related_name="menus")
    valid_on = models.DateField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class Report(models.Model):
    class Level(models.TextChoices):
        LOW = "low", "Небольшая очередь"
        MEDIUM = "medium", "Средняя очередь"
        HIGH = "high", "Большая очередь"

    canteen = models.ForeignKey(
        Canteen, on_delete=models.CASCADE, related_name="reports"
    )
    level = models.CharField(max_length=6, choices=Level.choices)
    submission_id = models.UUIDField(unique=True, editable=False)
    voter_id = models.UUIDField(null=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["canteen", "-created_at", "-id"]),
            models.Index(fields=["canteen", "voter_id", "-created_at", "-id"]),
        ]
