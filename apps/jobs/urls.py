"""URL routing for Architecture 9: Observability Metrics and Background Job Controls."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import JobExecutionLogViewSet, SystemMetricsView, TriggerScheduledJobView

router = DefaultRouter()
router.register(r"jobs/logs", JobExecutionLogViewSet, basename="job-log")

urlpatterns = [
    path("metrics/", SystemMetricsView.as_view(), name="ops-metrics"),
    path("jobs/trigger/", TriggerScheduledJobView.as_view(), name="ops-jobs-trigger"),
    path("", include(router.urls)),
]
