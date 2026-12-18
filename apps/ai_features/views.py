"""DRF Views for Architecture 7: /api/v1/ai/* endpoints."""

from drf_spectacular.utils import OpenApiExample, OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import permissions, status, viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsLibrarianOrAdmin
from apps.members.models import Member

from .models import ChatSession
from .serializers import (
    AutoCategorizeRequestSerializer,
    ChatRequestSerializer,
    ChatSessionSerializer,
    SmartSearchRequestSerializer,
)
from .services import (
    auto_categorize_book,
    forecast_book_demand,
    get_personalized_recommendations,
    handle_chat_message,
    smart_search_books,
)


class AIRecommendationsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        tags=["AI Features"],
        summary="Get personalized book recommendations",
        parameters=[
            OpenApiParameter(name="limit", type=int, required=False, default=5),
            OpenApiParameter(name="member_id", type=str, required=False, description="Optional target member ID (Staff only)"),
        ],
        responses={200: {"type": "object"}},
    )
    def get(self, request):
        limit = min(25, max(1, int(request.query_params.get("limit", 5))))
        member = None
        member_id = request.query_params.get("member_id")
        if member_id and request.user.is_library_staff:
            member = Member.objects.filter(pk=member_id).first()
        data = get_personalized_recommendations(user=request.user, member=member, limit=limit)
        return Response(data, status=status.HTTP_200_OK)


class AISmartSearchView(APIView):
    permission_classes = [permissions.AllowAny]

    @extend_schema(
        tags=["AI Features"],
        summary="Natural language semantic catalog search (GET)",
        parameters=[
            OpenApiParameter(name="q", type=str, required=True, description="Natural language search query"),
            OpenApiParameter(name="limit", type=int, required=False, default=10),
        ],
        responses={200: {"type": "object"}},
    )
    def get(self, request):
        query = request.query_params.get("q") or request.query_params.get("query") or ""
        limit = min(50, max(1, int(request.query_params.get("limit", 10))))
        data = smart_search_books(query=query, limit=limit, user=request.user)
        return Response(data, status=status.HTTP_200_OK)

    @extend_schema(
        tags=["AI Features"],
        summary="Natural language semantic catalog search (POST)",
        request=SmartSearchRequestSerializer,
        responses={200: {"type": "object"}},
        examples=[
            OpenApiExample(
                "Smart Search Query",
                value={"query": "available books on python web api published since 2020", "limit": 5},
                request_only=True,
            )
        ],
    )
    def post(self, request):
        serializer = SmartSearchRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = smart_search_books(
            query=serializer.validated_data["query"],
            limit=serializer.validated_data["limit"],
            user=request.user,
        )
        return Response(data, status=status.HTTP_200_OK)


class AIDemandForecastView(APIView):
    permission_classes = [IsLibrarianOrAdmin]

    @extend_schema(
        tags=["AI Features"],
        summary="Forecast book demand and restock recommendations (Staff)",
        parameters=[
            OpenApiParameter(name="horizon_days", type=int, required=False, default=30),
            OpenApiParameter(name="limit", type=int, required=False, default=10),
        ],
        responses={200: {"type": "object"}},
    )
    def get(self, request):
        horizon_days = min(365, max(7, int(request.query_params.get("horizon_days", 30))))
        limit = min(50, max(1, int(request.query_params.get("limit", 10))))
        data = forecast_book_demand(horizon_days=horizon_days, limit=limit, user=request.user)
        return Response(data, status=status.HTTP_200_OK)


class AIAutoCategorizeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        tags=["AI Features"],
        summary="Auto-categorize book metadata with Dewey & tag suggestions",
        request=AutoCategorizeRequestSerializer,
        responses={200: {"type": "object"}},
        examples=[
            OpenApiExample(
                "Auto-Categorize Example",
                value={
                    "title": "Introduction to Deep Learning and Neural Networks",
                    "description": "Machine learning algorithms, Python frameworks, and AI engineering.",
                    "tags": ["machine-learning", "python"],
                },
                request_only=True,
            )
        ],
    )
    def post(self, request):
        serializer = AutoCategorizeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        apply_id = serializer.validated_data.get("apply_to_book_id")
        if apply_id and not request.user.is_library_staff:
            raise PermissionDenied("Only librarians or administrators may apply categories directly to catalog books.")
        data = auto_categorize_book(
            title=serializer.validated_data["title"],
            description=serializer.validated_data.get("description", ""),
            tags=serializer.validated_data.get("tags", []),
            apply_to_book_id=apply_id,
            user=request.user,
        )
        return Response(data, status=status.HTTP_200_OK)


class AIChatbotView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        tags=["AI Features"],
        summary="Chat with the Kisii University Library AI Assistant",
        request=ChatRequestSerializer,
        responses={200: {"type": "object"}},
        examples=[
            OpenApiExample(
                "Ask Library Chatbot",
                value={"message": "Recommend me a book on distributed databases"},
                request_only=True,
            )
        ],
    )
    def post(self, request):
        serializer = ChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = handle_chat_message(
            user=request.user,
            message=serializer.validated_data["message"],
            session_id=serializer.validated_data.get("session_id"),
        )
        return Response(result, status=status.HTTP_200_OK)


@extend_schema_view(
    list=extend_schema(tags=["AI Features"], summary="List user's AI chat sessions"),
    retrieve=extend_schema(tags=["AI Features"], summary="Retrieve AI chat session history"),
)
class ChatSessionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ChatSession.objects.prefetch_related("messages").all()
    serializer_class = ChatSessionSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ChatSession.objects.none()
        return ChatSession.objects.prefetch_related("messages").filter(user=self.request.user)
