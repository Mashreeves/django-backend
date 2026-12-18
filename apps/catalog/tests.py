"""Tests for Catalog domain: Categories, Authors, Books, Filtering, RBAC & Inventory."""

from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.catalog.models import Author, Book, Category


class CatalogTests(APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.librarian = User.objects.create_user(
            email="lib@kisii.ac.ke",
            username="lib1",
            password="Password123!",
            role=User.Role.LIBRARIAN,
        )
        self.member = User.objects.create_user(
            email="mem@kisii.ac.ke",
            username="mem1",
            password="Password123!",
            role=User.Role.MEMBER,
        )

    def test_category_author_book_crud_and_filtering(self):
        # Member cannot create category
        self.client.force_authenticate(user=self.member)
        resp = self.client.post("/api/v1/categories/", {"name": "Computer Science"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

        # Librarian creates category, author, and book
        self.client.force_authenticate(user=self.librarian)
        cat_resp = self.client.post(
            "/api/v1/categories/",
            {"name": "Computer Science", "dewey_code": "004"},
            format="json",
        )
        self.assertEqual(cat_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(cat_resp.data["slug"], "computer-science")
        cat_id = cat_resp.data["id"]

        auth_resp = self.client.post(
            "/api/v1/authors/",
            {"first_name": "Martin", "last_name": "Kleppmann", "nationality": "German"},
            format="json",
        )
        self.assertEqual(auth_resp.status_code, status.HTTP_201_CREATED)
        author_id = auth_resp.data["id"]

        book_resp = self.client.post(
            "/api/v1/books/",
            {
                "isbn": "978-1-4493-7332-0",
                "title": "Designing Data-Intensive Applications",
                "publisher": "O'Reilly Media",
                "publication_year": 2017,
                "category_id": cat_id,
                "author_ids": [author_id],
                "total_copies": 4,
                "shelf_location": "CS-A12",
                "tags": ["distributed-systems", "databases"],
            },
            format="json",
        )
        self.assertEqual(book_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(book_resp.data["isbn"], "9781449373320")
        self.assertEqual(book_resp.data["available_copies"], 4)
        book_id = book_resp.data["id"]

        # Public read access with search & filter
        anon = APIClient()
        search_resp = anon.get("/api/v1/books/?search=Kleppmann&available_only=true")
        self.assertEqual(search_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(search_resp.data["count"], 1)
        self.assertEqual(search_resp.data["page"], 1)

        # Availability endpoint
        avail_resp = anon.get(f"/api/v1/books/{book_id}/availability/")
        self.assertEqual(avail_resp.status_code, status.HTTP_200_OK)
        self.assertTrue(avail_resp.data["is_available"])

        # Atomic inventory adjustment
        adj_resp = self.client.post(
            f"/api/v1/books/{book_id}/adjust-copies/",
            {"delta": -2, "reason": "Transferred to branch"},
            format="json",
        )
        self.assertEqual(adj_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(adj_resp.data["total_copies"], 2)
        self.assertEqual(adj_resp.data["available_copies"], 2)

        # Cannot adjust below 0
        bad_adj = self.client.post(
            f"/api/v1/books/{book_id}/adjust-copies/",
            {"delta": -5},
            format="json",
        )
        self.assertEqual(bad_adj.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(bad_adj.data["error"]["code"], "INVALID_INVENTORY_ADJUSTMENT")
