"""Common API contract serializers for OpenAPI schema completeness."""

from rest_framework import serializers


class ErrorBodySerializer(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()
    details = serializers.JSONField(allow_null=True, required=False)
    status_code = serializers.IntegerField()
    request_id = serializers.CharField(allow_null=True, required=False)
    timestamp = serializers.DateTimeField()


class StandardErrorSerializer(serializers.Serializer):
    error = ErrorBodySerializer()


class HealthResponseSerializer(serializers.Serializer):
    status = serializers.CharField()
    service = serializers.CharField()
    version = serializers.CharField()
    database = serializers.CharField()
    timestamp = serializers.DateTimeField()
