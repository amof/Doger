from django.shortcuts import render


def inventory(request):
    """The Gear inventory. Empty until Gear Items exist (ticket 03)."""
    return render(request, "gear/inventory.html", {"nav": "gear"})
