from unittest.mock import Mock, patch

import pytest
from requests.exceptions import Timeout
from rest_framework import status
from rest_framework.test import APIClient

from apps.nutrition import openfoodfacts
from apps.nutrition.models import FoodItem, FoodSource

pytestmark = pytest.mark.django_db


class TestOpenFoodFactsParsing:
    """Unit tests for the parsing logic in apps.nutrition.openfoodfacts —
    mocks `requests.get` directly, no DB/API involved."""

    def test_search_normalizes_matching_products(self):
        payload = {
            "products": [
                {
                    "code": "1234567890123",
                    "product_name": "Куриная грудка",
                    "brands": "БрендA, БрендB",
                    "nutriments": {
                        "energy-kcal_100g": 165,
                        "proteins_100g": 31,
                        "fat_100g": 3.6,
                        "carbohydrates_100g": 0,
                    },
                }
            ]
        }
        with patch("apps.nutrition.openfoodfacts.requests.get") as mock_get:
            mock_get.return_value = Mock(status_code=200, json=lambda: payload)
            results = openfoodfacts.search_products("chicken")

        assert results == [
            {
                "external_id": "1234567890123",
                "name": "Куриная грудка",
                "brand": "БрендA",
                "calories_per_100g": 165.0,
                "protein_per_100g": 31.0,
                "fat_per_100g": 3.6,
                "carbs_per_100g": 0.0,
            }
        ]

    def test_search_skips_products_missing_name_or_calories(self):
        payload = {
            "products": [
                {"code": "1", "product_name": "", "nutriments": {"energy-kcal_100g": 100}},
                {"code": "2", "product_name": "No calories", "nutriments": {}},
                {"code": None, "product_name": "No code", "nutriments": {"energy-kcal_100g": 100}},
            ]
        }
        with patch("apps.nutrition.openfoodfacts.requests.get") as mock_get:
            mock_get.return_value = Mock(status_code=200, json=lambda: payload)
            results = openfoodfacts.search_products("x")

        assert results == []

    def test_search_raises_on_request_failure(self):
        with patch("apps.nutrition.openfoodfacts.requests.get", side_effect=Timeout("timed out")):
            with pytest.raises(openfoodfacts.OpenFoodFactsError):
                openfoodfacts.search_products("x")


class TestExternalSearchView:
    def test_anonymous_cannot_search(self, api_client):
        response = api_client.get("/api/food-items/external-search/?q=chicken")
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_blank_query_returns_empty_results_without_calling_upstream(self, authenticated_client):
        with patch("apps.nutrition.views.openfoodfacts.search_products") as mock_search:
            response = authenticated_client.get("/api/food-items/external-search/?q=")
        assert response.status_code == status.HTTP_200_OK
        assert response.data["results"] == []
        mock_search.assert_not_called()

    def test_search_returns_normalized_results(self, authenticated_client):
        fake_results = [
            {
                "external_id": "123",
                "name": "Куриная грудка",
                "brand": "БрендA",
                "calories_per_100g": 165.0,
                "protein_per_100g": 31.0,
                "fat_per_100g": 3.6,
                "carbs_per_100g": 0.0,
            }
        ]
        with patch(
            "apps.nutrition.views.openfoodfacts.search_products", return_value=fake_results
        ):
            response = authenticated_client.get("/api/food-items/external-search/?q=chicken")
        assert response.status_code == status.HTTP_200_OK
        assert response.data["results"] == fake_results

    def test_upstream_failure_returns_502(self, authenticated_client):
        with patch(
            "apps.nutrition.views.openfoodfacts.search_products",
            side_effect=openfoodfacts.OpenFoodFactsError("boom"),
        ):
            response = authenticated_client.get("/api/food-items/external-search/?q=chicken")
        assert response.status_code == status.HTTP_502_BAD_GATEWAY


class TestImportExternalView:
    def import_payload(self, **overrides):
        payload = {
            "external_id": "123",
            "name": "Куриная грудка",
            "brand": "БрендA",
            "calories_per_100g": "165.00",
            "protein_per_100g": "31.00",
            "fat_per_100g": "3.60",
            "carbs_per_100g": "0.00",
        }
        payload.update(overrides)
        return payload

    def test_anonymous_cannot_import(self, api_client):
        response = api_client.post("/api/food-items/import-external/", self.import_payload())
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_import_creates_external_unverified_food_item(self, authenticated_client, regular_user):
        response = authenticated_client.post(
            "/api/food-items/import-external/", self.import_payload(), format="json"
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["source"] == "external"
        assert response.data["is_verified"] is False
        assert response.data["external_id"] == "123"

        food_item = FoodItem.objects.get(id=response.data["id"])
        assert food_item.owner_id == regular_user.id
        assert food_item.source == FoodSource.EXTERNAL

    def test_reimporting_same_product_returns_existing_item(
        self, authenticated_client, regular_user
    ):
        first = authenticated_client.post(
            "/api/food-items/import-external/", self.import_payload(), format="json"
        )
        second = authenticated_client.post(
            "/api/food-items/import-external/", self.import_payload(), format="json"
        )
        assert first.data["id"] == second.data["id"]
        assert FoodItem.objects.filter(owner=regular_user, external_id="123").count() == 1

    def test_two_users_importing_same_product_get_separate_rows(
        self, authenticated_client, other_user
    ):
        other_client = APIClient()
        other_client.force_authenticate(other_user)
        authenticated_client.post(
            "/api/food-items/import-external/", self.import_payload(), format="json"
        )
        other_client.post("/api/food-items/import-external/", self.import_payload(), format="json")
        assert FoodItem.objects.filter(external_id="123").count() == 2

    def test_invalid_payload_rejected(self, authenticated_client):
        response = authenticated_client.post(
            "/api/food-items/import-external/",
            self.import_payload(calories_per_100g="-5.00"),
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST


class TestImportExternalFoodItemService:
    def test_reimport_is_idempotent_at_the_service_layer(self, regular_user):
        from apps.nutrition import services

        first = services.import_external_food_item(
            user=regular_user,
            external_id="999",
            name="Тест",
            brand="",
            calories_per_100g=100,
            protein_per_100g=10,
            fat_per_100g=5,
            carbs_per_100g=20,
        )
        second = services.import_external_food_item(
            user=regular_user,
            external_id="999",
            name="Тест (другое имя)",
            brand="",
            calories_per_100g=200,
            protein_per_100g=20,
            fat_per_100g=10,
            carbs_per_100g=40,
        )
        assert first.id == second.id
        assert FoodItem.objects.get(id=first.id).name == "Тест"
