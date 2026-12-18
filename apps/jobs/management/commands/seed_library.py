"""Idempotent seed command populating sample Kisii University Library catalog, users, and mock students."""

from django.core.management.base import BaseCommand

from apps.accounts.models import User
from apps.catalog.models import Author, Book, Category
from apps.integrations.models import MockStudentRecord
from apps.integrations.student_registry import DEFAULT_MOCK_STUDENTS
from apps.members.models import Member
from apps.members.services import register_member


class Command(BaseCommand):
    help = "Seeds initial Kisii University Library data idempotently for development and testing."

    def handle(self, *args, **options):
        admin_user, admin_created = User.objects.get_or_create(
            email="admin@kisiiuniversity.ac.ke",
            defaults={
                "username": "admin",
                "first_name": "System",
                "last_name": "Administrator",
                "role": User.Role.ADMIN,
                "is_staff": True,
                "is_superuser": True,
                "is_verified": True,
            },
        )
        if admin_created or not admin_user.password or not admin_user.has_usable_password():
            admin_user.set_password("Admin@12345")
            admin_user.save(update_fields=["password"])

        librarian_user, lib_created = User.objects.get_or_create(
            email="librarian@kisiiuniversity.ac.ke",
            defaults={
                "username": "librarian",
                "first_name": "Chief",
                "last_name": "Librarian",
                "role": User.Role.LIBRARIAN,
                "is_verified": True,
            },
        )
        if lib_created or not librarian_user.password or not librarian_user.has_usable_password():
            librarian_user.set_password("Librarian@12345")
            librarian_user.save(update_fields=["password"])

        if not Member.objects.filter(user=admin_user).exists():
            register_member(
                user=admin_user,
                member_type=Member.MemberType.STAFF,
                faculty="Administration",
                department="Library Systems",
                phone_number="254712000001",
            )

        if not Member.objects.filter(user=librarian_user).exists():
            register_member(
                user=librarian_user,
                member_type=Member.MemberType.STAFF,
                faculty="University Library",
                department="Circulation",
                phone_number="254712000002",
            )

        if not Member.objects.filter(reg_no="IN13/00226/24").exists():
            register_member(
                email="brian.atambo@kisiiuniversity.ac.ke",
                password="Student@12345",
                first_name="Brian",
                last_name="Atambo",
                reg_no="IN13/00226/24",
                faculty="School of Information Science and Technology",
                department="Computing Sciences",
                phone_number="254712345678",
            )

        for reg_no, info in DEFAULT_MOCK_STUDENTS.items():
            MockStudentRecord.objects.get_or_create(
                reg_no=reg_no,
                defaults={
                    "full_name": info["full_name"],
                    "email": info.get("email", ""),
                    "faculty": info.get("faculty", ""),
                    "department": info.get("department", ""),
                    "program": info.get("program", ""),
                    "year_of_study": info.get("year_of_study", 3),
                    "enrollment_status": info.get("enrollment_status", "active"),
                    "is_eligible": info.get("is_eligible", True),
                },
            )

        cs_cat, _ = Category.objects.get_or_create(name="Computer Science", defaults={"dewey_code": "004"})
        se_cat, _ = Category.objects.get_or_create(name="Software Engineering", defaults={"dewey_code": "005.1"})
        econ_cat, _ = Category.objects.get_or_create(name="Business & Economics", defaults={"dewey_code": "330"})

        authors = {
            "martin": Author.objects.get_or_create(first_name="Robert C.", last_name="Martin")[0],
            "kleppmann": Author.objects.get_or_create(first_name="Martin", last_name="Kleppmann")[0],
            "cormen": Author.objects.get_or_create(first_name="Thomas H.", last_name="Cormen")[0],
            "vincent": Author.objects.get_or_create(first_name="William S.", last_name="Vincent")[0],
            "mankiw": Author.objects.get_or_create(first_name="N. Gregory", last_name="Mankiw")[0],
        }

        sample_books = [
            ("9780132350884", "Clean Code", se_cat, [authors["martin"]], 2008, 4, "CS-A01", ["software", "clean-code"]),
            ("9781449373320", "Designing Data-Intensive Applications", cs_cat, [authors["kleppmann"]], 2017, 3, "CS-A02", ["databases", "distributed"]),
            ("9780262033848", "Introduction to Algorithms", cs_cat, [authors["cormen"]], 2009, 5, "CS-A03", ["algorithms", "data-structures"]),
            ("9781735467221", "Django for APIs", se_cat, [authors["vincent"]], 2022, 3, "CS-B01", ["django", "python", "rest-api"]),
            ("9781305585126", "Principles of Economics", econ_cat, [authors["mankiw"]], 2018, 4, "EC-101", ["economics", "finance"]),
        ]
        for isbn, title, cat, auth_list, year, copies, shelf, tags in sample_books:
            book, created = Book.objects.get_or_create(
                isbn=isbn,
                defaults={
                    "title": title,
                    "category": cat,
                    "publication_year": year,
                    "total_copies": copies,
                    "available_copies": copies,
                    "shelf_location": shelf,
                    "tags": tags,
                },
            )
            if created:
                book.authors.set(auth_list)

        self.stdout.write(self.style.SUCCESS("Kisii University Library seed data populated successfully."))
