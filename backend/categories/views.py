import uuid

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics
from rest_framework.request import Request
from rest_framework.response import Response

from categories.selectors.categories import categories_for
from categories.serializers import (
    CategoryInputSerializer,
    CategorySerializer,
    CategoryUpdateSerializer,
)
from categories.services.categories import create_category, delete_category, update_category
from core.concurrency import ensure_not_stale
from core.errors import field_error
from core.schema import IF_UNMODIFIED_SINCE


class CategoryListView(generics.ListAPIView):
    serializer_class = CategorySerializer

    def get_queryset(self):
        return categories_for(self.request.user)

    @extend_schema(operation_id="listCategories", tags=["categories"])
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)

    @extend_schema(
        operation_id="createCategory",
        tags=["categories"],
        request=CategoryInputSerializer,
        responses={201: CategorySerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = CategoryInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category = create_category(request.user, serializer.validated_data)
        return Response(
            CategorySerializer(categories_for(request.user).get(id=category.id)).data, status=201
        )


class CategoryDetailView(generics.GenericAPIView):
    serializer_class = CategorySerializer
    lookup_field = "id"

    def get_queryset(self):
        return categories_for(self.request.user)

    @extend_schema(
        operation_id="getCategory", tags=["categories"], responses={200: CategorySerializer}
    )
    def get(self, request: Request, id: str) -> Response:
        return Response(CategorySerializer(self.get_object()).data)

    @extend_schema(
        operation_id="updateCategory",
        tags=["categories"],
        parameters=[IF_UNMODIFIED_SINCE],
        request=CategoryUpdateSerializer,
        responses={200: CategorySerializer},
    )
    def patch(self, request: Request, id: str) -> Response:
        category = self.get_object()
        serializer = CategoryUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        ensure_not_stale(request, category, CategorySerializer(category).data)
        update_category(category, serializer.validated_data)
        return Response(CategorySerializer(self.get_queryset().get(id=category.id)).data)

    @extend_schema(
        operation_id="deleteCategory",
        tags=["categories"],
        parameters=[
            OpenApiParameter(
                "reassign_to", OpenApiTypes.UUID, OpenApiParameter.QUERY, required=False
            ),
        ],
        responses={204: None},
    )
    def delete(self, request: Request, id: str) -> Response:
        category = self.get_object()
        raw = request.query_params.get("reassign_to")
        reassign: uuid.UUID | None = None
        if raw:
            try:
                reassign = uuid.UUID(raw)
            except ValueError as exc:
                raise field_error("reassign_to", "invalid", "Must be a UUID.") from exc
        delete_category(category, reassign)
        return Response(status=204)
