"""DRF serializers for Member management."""

from rest_framework import serializers

from apps.accounts.models import User

from .models import Member
from .services import register_member


class MemberSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", read_only=True)
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    user_role = serializers.CharField(source="user.role", read_only=True)
    is_expired = serializers.ReadOnlyField()

    class Meta:
        model = Member
        fields = [
            "id",
            "user",
            "email",
            "full_name",
            "user_role",
            "member_code",
            "reg_no",
            "member_type",
            "faculty",
            "department",
            "phone_number",
            "address",
            "status",
            "max_borrow_limit",
            "loan_period_days",
            "verified_with_registry",
            "verified_at",
            "membership_expires_at",
            "is_expired",
            "suspension_reason",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "user",
            "member_code",
            "status",
            "verified_with_registry",
            "verified_at",
            "suspension_reason",
            "created_at",
            "updated_at",
        ]


class MemberCreateSerializer(serializers.Serializer):
    user_id = serializers.PrimaryKeyRelatedField(
        source="user",
        queryset=User.objects.all(),
        required=False,
        allow_null=True,
    )
    email = serializers.EmailField(required=False)
    password = serializers.CharField(write_only=True, required=False, min_length=8)
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    reg_no = serializers.CharField(max_length=50, required=False, allow_null=True, allow_blank=True)
    member_type = serializers.ChoiceField(choices=Member.MemberType.choices, default=Member.MemberType.STUDENT)
    faculty = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    department = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    phone_number = serializers.CharField(max_length=25, required=False, allow_blank=True, default="")
    address = serializers.CharField(required=False, allow_blank=True, default="")
    max_borrow_limit = serializers.IntegerField(min_value=1, max_value=50, required=False)
    loan_period_days = serializers.IntegerField(min_value=1, max_value=180, required=False)

    def validate_reg_no(self, value):
        if value == "":
            return None
        if value and Member.objects.filter(reg_no__iexact=value).exists():
            raise serializers.ValidationError("A member with this registration number already exists.")
        return value

    def create(self, validated_data):
        return register_member(**validated_data)


class MemberSuspendSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class MemberActivateSerializer(serializers.Serializer):
    extend_days = serializers.IntegerField(min_value=1, max_value=1825, required=False, allow_null=True)
