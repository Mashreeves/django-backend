"""Management command to verify the configured SQL database connection (MySQL/Postgres/SQLite)."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.utils import OperationalError


class Command(BaseCommand):
    help = "Tests the configured Django database connection and prints server diagnostics."

    def add_arguments(self, parser):
        parser.add_argument(
            "--create-db",
            action="store_true",
            help="Create the target MySQL database if it does not already exist.",
        )

    def handle(self, *args, **options):
        db = settings.DATABASES["default"]
        engine = db.get("ENGINE", "")
        db_name = db.get("NAME")
        self.stdout.write(f"Engine : {engine}")
        self.stdout.write(f"DB Name: {db_name}")
        if db.get("HOST"):
            self.stdout.write(f"Host   : {db.get('HOST')}:{db.get('PORT', '3306')}")
            self.stdout.write(f"User   : {db.get('USER')}")

        if options.get("create_db") and "mysql" in engine:
            import MySQLdb

            conn = MySQLdb.connect(
                host=db.get("HOST") or "127.0.0.1",
                port=int(db.get("PORT") or 3306),
                user=db.get("USER") or "root",
                passwd=db.get("PASSWORD") or "",
                charset="utf8mb4",
            )
            try:
                with conn.cursor() as cur:
                    safe_name = str(db_name).replace("`", "")
                    cur.execute(
                        f"CREATE DATABASE IF NOT EXISTS `{safe_name}` "
                        f"CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                    )
                conn.commit()
                self.stdout.write(self.style.SUCCESS(f"Ensured MySQL database `{safe_name}` exists."))
            finally:
                conn.close()

        try:
            with connection.cursor() as cursor:
                if "sqlite" in engine:
                    cursor.execute("SELECT sqlite_version()")
                    version = f"SQLite {cursor.fetchone()[0]}"
                else:
                    cursor.execute("SELECT VERSION()")
                    version = cursor.fetchone()[0]
                tables = connection.introspection.table_names(cursor)
        except OperationalError as exc:
            err_text = str(exc)
            self.stderr.write(self.style.ERROR(f"\nDatabase connection FAILED: {err_text}"))
            if "1049" in err_text or "Unknown database" in err_text:
                self.stderr.write(
                    self.style.WARNING(
                        f"Tip: Create the database in MySQL Workbench first:\n"
                        f"  CREATE DATABASE IF NOT EXISTS `{db.get('NAME')}` "
                        f"CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
                    )
                )
            elif "1045" in err_text or "Access denied" in err_text:
                self.stderr.write(
                    self.style.WARNING("Tip: Verify MYSQL_USER and MYSQL_PASSWORD in your .env file.")
                )
            elif "2002" in err_text or "2003" in err_text or "Can't connect" in err_text:
                self.stderr.write(
                    self.style.WARNING(
                        "Tip: Ensure the MySQL Server Windows service is running and MYSQL_HOST/MYSQL_PORT match MySQL Workbench."
                    )
                )
            raise CommandError("Database connection test failed.") from exc

        self.stdout.write(self.style.SUCCESS(f"\nConnection OK! Server version: {version}"))
        self.stdout.write(f"Tables currently in database: {len(tables)}")
        if len(tables) == 0:
            self.stdout.write(
                self.style.WARNING(
                    "Database is empty. Run `python manage.py migrate` and `python manage.py seed_library` next."
                )
            )
