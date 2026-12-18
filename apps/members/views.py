"""DRF ViewSet for Library Member lifecycle management."""

from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import IsLibrarianOrAdmin, IsOwnerOrStaff
from apps.common.exceptions import ResourceNotFoundError

from .models import Member
from .serializers import (
    MemberActivateSerializer,
    MemberCreateSerializer,
    MemberSerializer,
    MemberSuspendSerializer,
)
from .services import activate_member, get_member_eligibility, suspend_member


@extend_schema_view(
    list=extend_schema(tags=["Members"], summary="List library members"),
    retrieve=extend_schema(tags=["Members"], summary="Retrieve member profile"),
    update=extend_schema(tags=["Members"], summary="Update member profile"),
    partial_update=extend_schema(tags=["Members"], summary="Partially update member profile"),
    destroy=extend_schema(tags=["Members"], summary="Delete member profile (Staff)"),
)
class MemberViewSet(viewsets.ModelViewSet):
    queryset = Member.objects.select_related("user").all()
    serializer_class = MemberSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filterset_fields = ["member_type", "status", "verified_with_registry", "faculty", "department"]
    search_fields = [
        "member_code",
        "reg_no",
        "user__email",
        "user__first_name",
        "user__last_name",
        "phone_number",
    ]
    ordering_fields = ["created_at", "member_code", "status"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Member.objects.none()
        qs = Member.objects.select_related("user")
        if self.request.user.is_library_staff:
            return qs
        return qs.filter(user=self.request.user)

    def get_permissions(self):
        if self.action in ("destroy", "suspend", "activate"):
            return [IsLibrarianOrAdmin()]
        return [permissions.IsAuthenticated(), IsOwnerOrStaff()]

    @extend_schema(
        tags=["Members"],
        summary="Register a library member",
        request=MemberCreateSerializer,
        responses={201: MemberSerializer},
    )
    def create(self, request, *args, **kwargs):
        data = request.data.copy()
        # Non-staff users can only register their own member profile
        if not request.user.is_library_staff:
            data["user_id"] = str(request.user.id)
        serializer = MemberCreateSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        member = serializer.save()
        return Response(MemberSerializer(member).data, status=status.HTTP_201_CREATED)

    @extend_schema(tags=["Members"], summary="Get authenticated user's member profile", responses={200: MemberSerializer})
    @action(detail=False, methods=["get"])
    def me(self, request):
        member = Member.objects.select_related("user").filter(user=request.user).first()
        if not member:
            raise ResourceNotFoundError("No library member profile found for current user.", code="MEMBER_NOT_FOUND")
        return Response(MemberSerializer(member).data)

    @extend_schema(
        tags=["Members"],
        summary="Suspend a library member (Staff)",
        request=MemberSuspendSerializer,
        responses={200: MemberSerializer},
    )
    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        member = self.get_object()
        serializer = MemberSuspendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        member = suspend_member(member, reason=serializer.validated_data.get("reason", ""))
        return Response(MemberSerializer(member).data)

    @extend_schema(
        tags=["Members"],
        summary="Activate or renew a library member (Staff)",
        request=MemberActivateSerializer,
        responses={200: MemberSerializer},
    )
    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        member = self.get_object()
        serializer = MemberActivateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        member = activate_member(member, extend_days=serializer.validated_data.get("extend_days"))
        return Response(MemberSerializer(member).data)

    @extend_schema(tags=["Members"], summary="Check member borrowing eligibility")
    @action(detail=True, methods=["get"])
    def eligibility(self, request, pk=None):
        member = self.get_object()
        return Response(get_member_eligibility(member))
