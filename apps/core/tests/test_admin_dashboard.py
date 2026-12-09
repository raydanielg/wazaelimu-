import pytest
from django.test import Client

from apps.core.tests.factories import UserFactory


@pytest.mark.django_db
def test_admin_dashboard_uses_wazaelimu_control_center():
    admin_user = UserFactory(is_staff=True, is_superuser=True)
    client = Client()
    client.force_login(admin_user)

    response = client.get("/admin/")
    page = response.content.decode()

    assert response.status_code == 200
    assert "core/admin_index.html" in [template.name for template in response.templates]
    assert "Welcome to WazaElimu+" in page
    assert "Platform modules" in page
    assert "/static/core/admin-dashboard.css" in page
