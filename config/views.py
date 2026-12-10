from django.conf import settings
from django.shortcuts import render


def home(request):
    return render(request, "core/welcome.html", {"debug_mode": settings.DEBUG})
