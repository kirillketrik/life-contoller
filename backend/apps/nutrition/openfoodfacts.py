"""Thin proxy client for the Open Food Facts product search API — Phase 3 of
the nutrition module. Deliberately synchronous (`requests`, short timeout)
since it's called from a single DRF action in response to a user typing into
a search box, not a background job — the Celery pathway CLAUDE.md documents
as "set up ahead of need" isn't warranted here.
"""

from __future__ import annotations

import requests

SEARCH_URL = "https://world.openfoodfacts.org/cgi/search.pl"
REQUEST_TIMEOUT = 5  # seconds
FIELDS = "code,product_name,brands,nutriments"
USER_AGENT = "LifeController/1.0 (personal life-tracking app)"


class OpenFoodFactsError(Exception):
    """Raised when the external search request fails, times out, or returns
    an unparseable response — caught by the view and surfaced as a 502."""


def search_products(query: str, *, page_size: int = 20) -> list[dict]:
    """Searches Open Food Facts by free-text `query`, returning normalized
    dicts shaped exactly like `FoodItem`'s writable macro fields
    (`external_id`/`name`/`brand`/`calories_per_100g`/`protein_per_100g`/
    `fat_per_100g`/`carbs_per_100g`) — so a search result and an
    already-imported `FoodItem` look identical to the frontend and to
    `services.import_external_food_item`.
    """
    try:
        response = requests.get(
            SEARCH_URL,
            params={
                "search_terms": query,
                "search_simple": 1,
                "action": "process",
                "json": 1,
                "page_size": page_size,
                "fields": FIELDS,
            },
            timeout=REQUEST_TIMEOUT,
            headers={"User-Agent": USER_AGENT},
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise OpenFoodFactsError(str(exc)) from exc

    results = []
    for product in payload.get("products", []):
        parsed = _parse_product(product)
        if parsed is not None:
            results.append(parsed)
    return results


def _parse_product(product: dict) -> dict | None:
    """Skips a product missing a name, barcode, or calorie value — it can't
    seed a usable `FoodItem` row (`calories_per_100g` is a required, non-null
    column)."""
    name = (product.get("product_name") or "").strip()
    code = product.get("code")
    nutriments = product.get("nutriments") or {}
    calories = nutriments.get("energy-kcal_100g")
    if not name or not code or calories is None:
        return None
    return {
        "external_id": str(code),
        "name": name,
        "brand": (product.get("brands") or "").split(",")[0].strip(),
        "calories_per_100g": round(float(calories), 2),
        "protein_per_100g": round(float(nutriments.get("proteins_100g") or 0), 2),
        "fat_per_100g": round(float(nutriments.get("fat_100g") or 0), 2),
        "carbs_per_100g": round(float(nutriments.get("carbohydrates_100g") or 0), 2),
    }
