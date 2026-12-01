from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from . import openfoodfacts, selectors, services
from .models import FoodItem, MealEntry, MealPlanEntry, NutrientType, Recipe
from .permissions import (
    FoodItemPermission,
    MealEntryPermission,
    MealPlanEntryPermission,
    NutrientTypePermission,
    RecipePermission,
)
from .serializers import (
    DuplicateMealPlanDaySerializer,
    ExternalFoodItemImportSerializer,
    FoodItemSerializer,
    MealEntrySerializer,
    MealPlanEntrySerializer,
    NutrientTypeSerializer,
    RecipeSerializer,
)


class NutrientTypeViewSet(viewsets.ModelViewSet):
    serializer_class = NutrientTypeSerializer
    permission_classes = [NutrientTypePermission]
    queryset = NutrientType.objects.none()  # required for router basename inference

    def get_queryset(self):
        return selectors.nutrient_type_list()


class FoodItemViewSet(viewsets.ModelViewSet):
    serializer_class = FoodItemSerializer
    permission_classes = [FoodItemPermission]
    queryset = FoodItem.objects.none()  # required for router basename inference

    def get_queryset(self):
        return selectors.food_item_list_for_user(
            user=self.request.user, search=self.request.query_params.get("search")
        )

    @action(detail=False, methods=["get"], url_path="external-search")
    def external_search(self, request):
        """Proxies a free-text search to Open Food Facts — read-only, not
        scoped to the requesting user (the external catalog isn't
        per-owner), gated only by authentication like the rest of this
        viewset. Returns `{"results": []}` for a blank query rather than
        proxying an unbounded "browse everything" request upstream."""
        query = request.query_params.get("q", "").strip()
        if not query:
            return Response({"results": []})
        try:
            results = openfoodfacts.search_products(query)
        except openfoodfacts.OpenFoodFactsError:
            return Response(
                {"detail": "External food search is temporarily unavailable."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response({"results": results})

    @action(detail=False, methods=["post"], url_path="import-external")
    def import_external(self, request):
        """Caches one selected Open Food Facts search result into the
        requesting user's own `FoodItem` table — see
        `services.import_external_food_item`."""
        serializer = ExternalFoodItemImportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        food_item = services.import_external_food_item(
            user=request.user, **serializer.validated_data
        )
        return Response(FoodItemSerializer(food_item).data, status=status.HTTP_201_CREATED)


class RecipeViewSet(viewsets.ModelViewSet):
    serializer_class = RecipeSerializer
    permission_classes = [RecipePermission]
    queryset = Recipe.objects.none()  # required for router basename inference

    def get_queryset(self):
        return selectors.recipe_list_for_user(
            user=self.request.user, search=self.request.query_params.get("search")
        )


class MealEntryViewSet(viewsets.ModelViewSet):
    """Logging a meal (create/update/delete) recomputes that day's
    materialized daily-total `MetricEntry` rows — see
    `services.recompute_daily_nutrition_metrics`. An update recomputes both
    the entry's date before and after the save, in case the date itself
    changed."""

    serializer_class = MealEntrySerializer
    permission_classes = [MealEntryPermission]
    queryset = MealEntry.objects.none()  # required for router basename inference

    def get_queryset(self):
        return selectors.meal_entry_list_for_user(
            user=self.request.user, entry_date=self.request.query_params.get("date")
        )

    def perform_create(self, serializer):
        instance = serializer.save()
        services.recompute_daily_nutrition_metrics(
            user=instance.owner, entry_date=instance.datetime.date()
        )

    def perform_update(self, serializer):
        old_date = serializer.instance.datetime.date()
        instance = serializer.save()
        new_date = instance.datetime.date()
        services.recompute_daily_nutrition_metrics(user=instance.owner, entry_date=old_date)
        if new_date != old_date:
            services.recompute_daily_nutrition_metrics(user=instance.owner, entry_date=new_date)

    def perform_destroy(self, instance):
        user = instance.owner
        entry_date = instance.datetime.date()
        instance.delete()
        services.recompute_daily_nutrition_metrics(user=user, entry_date=entry_date)


class MealPlanEntryViewSet(viewsets.ModelViewSet):
    """Planned meals — ownership-scoped like `MealEntryViewSet`, but a plan
    by itself never touches the daily-total materialization: only the
    `mark_eaten` action does, by creating a real `MealEntry` (which goes
    through the normal `MealEntryViewSet`-equivalent recompute)."""

    serializer_class = MealPlanEntrySerializer
    permission_classes = [MealPlanEntryPermission]
    queryset = MealPlanEntry.objects.none()  # required for router basename inference

    def get_queryset(self):
        params = self.request.query_params
        return selectors.meal_plan_entry_list_for_user(
            user=self.request.user,
            date=params.get("date"),
            start_date=params.get("start_date"),
            end_date=params.get("end_date"),
        )

    @action(detail=True, methods=["post"], url_path="mark-eaten")
    def mark_eaten(self, request, pk=None):
        plan_entry = self.get_object()
        try:
            services.mark_meal_plan_entry_eaten(plan_entry=plan_entry)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)
        plan_entry.refresh_from_db()
        serializer = self.get_serializer(plan_entry)
        return Response(serializer.data)

    @action(detail=False, methods=["post"], url_path="duplicate-day")
    def duplicate_day(self, request):
        input_serializer = DuplicateMealPlanDaySerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        created = services.duplicate_meal_plan_day(
            user=request.user, **input_serializer.validated_data
        )
        serializer = self.get_serializer(created, many=True)
        return Response(serializer.data, status=status.HTTP_201_CREATED)
