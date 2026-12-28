from unittest import TestCase

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase
from django.urls import reverse

from config.settings import database_config_from_url


class HealthEndpointTests(SimpleTestCase):
    def test_health_endpoint_returns_minimal_status(self):
        response = self.client.get(reverse("healthz"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_health_endpoint_rejects_non_get_requests(self):
        response = self.client.post(reverse("healthz"))

        self.assertEqual(response.status_code, 405)


class DatabaseUrlParsingTests(TestCase):
    def test_parses_railway_postgres_url_without_exposing_password(self):
        config = database_config_from_url(
            "postgresql://dwp-user:p%40ss%3Aword@postgres.railway.internal:5432/railway?sslmode=require"
        )

        self.assertEqual(config["NAME"], "railway")
        self.assertEqual(config["USER"], "dwp-user")
        self.assertEqual(config["PASSWORD"], "p@ss:word")
        self.assertEqual(config["HOST"], "postgres.railway.internal")
        self.assertEqual(config["OPTIONS"], {"sslmode": "require"})

    def test_rejects_non_postgresql_url(self):
        with self.assertRaisesRegex(ImproperlyConfigured, r"DATABASE_URL must use PostgreSQL\."):
            database_config_from_url("mysql://user:pass@db.example/railway")
