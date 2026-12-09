from celery import shared_task

from apps.notifications.services.scheduling_service import SchedulingService


@shared_task(name="notifications.execute_schedules")
def execute_schedules():
    return SchedulingService().execute_due()
