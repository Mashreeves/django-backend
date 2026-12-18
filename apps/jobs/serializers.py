"""DRF Serializers for Background Jobs & Observability."""

from rest_framework import serializers

from .models import JobExecutionLog
from .tasks import JOB_REGISTRY


class JobExecutionLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = JobExecutionLog
        fields = [
            "id",
            "job_name",
            "trigger_source",
            "triggered_by",
            "status",
            "started_at",
            "finished_at",
            "duration_ms",
            "result_summary",
            "error_message",
        ]
        read_only_fields = fields


class TriggerJobSerializer(serializers.Serializer):
    job = serializers.ChoiceField(choices=list(JOB_REGISTRY.keys()) + ["all"])
