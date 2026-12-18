from django.contrib import admin

from .models import JobExecutionLog


@admin.register(JobExecutionLog)
class JobExecutionLogAdmin(admin.ModelAdmin):
    list_display = ("job_name", "trigger_source", "status", "duration_ms", "started_at")
    list_filter = ("job_name", "status", "trigger_source")
