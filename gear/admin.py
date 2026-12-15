from django.contrib import admin

from .models import Category, GearItem


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "position")
    list_filter = ("owner",)


@admin.register(GearItem)
class GearItemAdmin(admin.ModelAdmin):
    list_display = ("name", "brand", "category", "weight_grams", "quantity_owned", "owner")
    list_filter = ("owner",)
    search_fields = ("name", "brand")
