"""Cron-compatible management command to run library scheduled background jobs."""

import json

from django.core.management.base import BaseCommand

from apps.jobs.models import JobExecutionLog
from apps.jobs.tasks import JOB_REGISTRY


class Command(BaseCommand):
    help = "Run scheduled library background jobs (overdue checks, due reminders, reservation expiry, notification retries)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--job",
            choices=list(JOB_REGISTRY.keys()) + ["all"],
            default="all",
            help="Which scheduled job to run (default: all).",
        )

    def handle(self, *args, **options):
        job_key = options["job"]
        keys = list(JOB_REGISTRY.keys()) if job_key == "all" else [job_key]
        results = {}
        for k in keys:
            results[k] = JOB_REGISTRY[k](trigger_source=JobExecutionLog.TriggerSource.CLI)
        self.stdout.write(self.style.SUCCESS(json.dumps(results, indent=2)))
