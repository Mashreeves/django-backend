"""Tests for Architecture 7: AI Recommendations, Smart Search, Demand Forecast, Auto-Categorize & Chatbot."""

from decimal import Decimal

from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.catalog.models import Author, Book, Category
from apps.circulation.models import Fine
from apps.circulation.services import borrow_book, create_reservation
from apps.members.services import register_member


class AIFeaturesTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.librarian = User.objects.create_user(
            email="crispers@kisii.ac.ke",
            username="crispers",
            password="Password123!",
            role=User.Role.LIBRARIAN,
        )
        cls.member = register_member(
            email="reader_ai@kisii.ac.ke",
            first_name="Reader",
            last_name="One",
            reg_no="IN13/00070/24",
        )
        cls.peer = register_member(
            email="peer_ai@kisii.ac.ke",
            first_name="Peer",
            last_name="Two",
            reg_no="IN13/00071/24",
        )
        cls.cs_cat = Category.objects.create(name="Computer Science", dewey_code="004")
        cls.econ_cat = Category.objects.create(name="Business & Economics", dewey_code="330")
        cls.author = Author.objects.create(first_name="Martin", last_name="Kleppmann")

        cls.book_ddia = Book.objects.create(
            isbn="9781449373320",
            title="Designing Data-Intensive Applications",
            description="Distributed databases, replication, partitioning, and scalable systems.",
            publication_year=2017,
            category=cls.cs_cat,
            total_copies=2,
            available_copies=2,
            shelf_location="CS-101",
            tags=["databases", "distributed"],
        )
        cls.book_ddia.authors.add(cls.author)

        cls.book_django = Book.objects.create(
            isbn="9781735467221",
            title="Django for APIs",
            description="Build Python REST APIs and scalable web backends with Django.",
            publication_year=2022,
            category=cls.cs_cat,
            total_copies=2,
            available_copies=2,
            shelf_location="CS-102",
            tags=["python", "django", "api"],
        )
        cls.book_econ = Book.objects.create(
            isbn="9780134797731",
            title="Principles of Macroeconomics",
            description="Fiscal policy, inflation, monetary banking and national income.",
            publication_year=2019,
            category=cls.econ_cat,
            total_copies=2,
            available_copies=2,
            shelf_location="EC-201",
            tags=["economics", "finance"],
        )

        # Build loan & waitlist signals
        borrow_book(book_id=cls.book_ddia.id, member=cls.member)
        borrow_book(book_id=cls.book_ddia.id, member=cls.peer)
        borrow_book(book_id=cls.book_django.id, member=cls.peer)
        Fine.objects.create(member=cls.member, amount=Decimal("60.00"), reason=Fine.Reason.OVERDUE)

    def setUp(self):
        self.client = APIClient()

    def test_personalized_recommendations_prioritizes_peer_and_topic_match(self):
        self.client.force_authenticate(user=self.member.user)
        resp = self.client.get("/api/v1/ai/recommendations/?limit=3")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["strategy"], "hybrid_collaborative_content")
        # Django for APIs matches same CS category + peer collaborative signal
        self.assertEqual(resp.data["recommendations"][0]["title"], "Django for APIs")

    def test_natural_language_smart_search(self):
        resp = self.client.post(
            "/api/v1/ai/search/",
            {"query": "available books on python web api published since 2020"},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertTrue(resp.data["parsed_intent"]["available_only"])
        self.assertEqual(resp.data["parsed_intent"]["year_min"], 2020)
        self.assertEqual(resp.data["results"][0]["title"], "Django for APIs")

    def test_demand_forecasting_staff_only(self):
        # Member forbidden
        self.client.force_authenticate(user=self.member.user)
        self.assertEqual(self.client.get("/api/v1/ai/demand-forecast/").status_code, status.HTTP_403_FORBIDDEN)

        # Librarian succeeds and ranks high-demand book first
        self.client.force_authenticate(user=self.librarian)
        resp = self.client.get("/api/v1/ai/demand-forecast/?horizon_days=30")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(resp.data["forecasts"]), 1)
        self.assertEqual(resp.data["forecasts"][0]["title"], "Designing Data-Intensive Applications")

    def test_auto_categorize_and_apply(self):
        self.client.force_authenticate(user=self.librarian)
        resp = self.client.post(
            "/api/v1/ai/categorize/",
            {
                "title": "Introduction to Deep Learning and Neural Networks",
                "description": "Machine learning algorithms, Python frameworks, and AI engineering.",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["suggested_category"]["category_name"], "Computer Science")
        self.assertGreater(resp.data["confidence"], 0.3)

    def test_chatbot_conversation_loans_fines_and_catalog(self):
        self.client.force_authenticate(user=self.member.user)
        chat1 = self.client.post(
            "/api/v1/ai/chat/",
            {"message": "How much do I owe in fines?"},
            format="json",
        )
        self.assertEqual(chat1.status_code, status.HTTP_200_OK)
        self.assertEqual(chat1.data["intent"], "check_my_fines")
        self.assertIn("60.00", chat1.data["reply"])
        session_id = chat1.data["session_id"]

        chat2 = self.client.post(
            "/api/v1/ai/chat/",
            {"session_id": session_id, "message": "What books do I currently have borrowed?"},
            format="json",
        )
        self.assertEqual(chat2.status_code, status.HTTP_200_OK)
        self.assertEqual(chat2.data["intent"], "check_my_loans")
        self.assertIn("Designing Data-Intensive Applications", chat2.data["reply"])

        # Inspect persistent chat session history
        sess_resp = self.client.get(f"/api/v1/ai/chat/sessions/{session_id}/")
        self.assertEqual(sess_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(sess_resp.data["messages"]), 4)
