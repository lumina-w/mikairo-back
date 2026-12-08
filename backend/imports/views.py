from typing import Any

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.parsers import MultiPartParser
from rest_framework.renderers import BaseRenderer, JSONRenderer
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.idempotency import idempotent
from core.schema import IDEMPOTENCY_KEY
from imports.models import ImportJob
from imports.serializers import ImportConfirmSerializer, ImportJobSerializer, ImportUploadSerializer
from imports.services.jobs import TEMPLATE, confirm, upload


class CSVRenderer(BaseRenderer):
    media_type = "text/csv"
    format = "csv"
    charset = "utf-8"

    def render(
        self, data: Any, accepted_media_type: Any = None, renderer_context: Any = None
    ) -> Any:
        return data


class ImportTemplateView(APIView):
    renderer_classes = [CSVRenderer, JSONRenderer]

    @extend_schema(
        operation_id="getImportTemplate",
        tags=["imports"],
        parameters=[OpenApiParameter("format", exclude=True)],
        responses={(200, "text/csv"): OpenApiTypes.STR},
    )
    def get(self, request: Request) -> HttpResponse:
        response = HttpResponse(TEMPLATE, content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="habits-template.csv"'
        return response


class ImportUploadView(APIView):
    parser_classes = [MultiPartParser]
    throttle_scope = "import"

    @extend_schema(
        operation_id="uploadHabitImport",
        tags=["imports"],
        parameters=[IDEMPOTENCY_KEY],
        request={"multipart/form-data": ImportUploadSerializer},
        responses={201: ImportJobSerializer},
    )
    @idempotent("uploadHabitImport")
    def post(self, request: Request) -> Response:
        data = ImportUploadSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        job = upload(request.user, data.validated_data["file"])
        return Response(ImportJobSerializer(job).data, status=201)


def _job(request: Request, id: str) -> ImportJob:
    user: Any = request.user
    return get_object_or_404(ImportJob, id=id, user=user)


class ImportConfirmView(APIView):
    throttle_scope = "import"

    @extend_schema(
        operation_id="confirmImport",
        tags=["imports"],
        parameters=[IDEMPOTENCY_KEY],
        request=ImportConfirmSerializer,
        responses={200: ImportJobSerializer},
    )
    @idempotent("confirmImport")
    def post(self, request: Request, id: str) -> Response:
        job = _job(request, id)
        data = ImportConfirmSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        job = confirm(request.user, job, data.validated_data["mode"], request=request)
        return Response(ImportJobSerializer(job).data)


class ImportDetailView(APIView):
    @extend_schema(operation_id="getImport", tags=["imports"], responses={200: ImportJobSerializer})
    def get(self, request: Request, id: str) -> Response:
        return Response(ImportJobSerializer(_job(request, id)).data)
