import threading

import pytest
from django.db import IntegrityError, connections

from apps.access_control.tests.conftest import grant_role

pytestmark = pytest.mark.django_db(transaction=True)


def test_concurrent_duplicate_active_assignments_are_prevented(rbac_user):
    results = []

    def create_assignment():
        try:
            grant_role(rbac_user, "creator")
            results.append("created")
        except IntegrityError:
            results.append("conflict")
        finally:
            connections.close_all()

    first = threading.Thread(target=create_assignment)
    second = threading.Thread(target=create_assignment)
    first.start()
    second.start()
    first.join()
    second.join()
    assert sorted(results) == ["conflict", "created"]
