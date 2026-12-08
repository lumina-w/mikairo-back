from pathlib import Path

from django.http import FileResponse
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import DataExport, ExportStatus
from accounts.serializers import (
    AccountDeletionRequestSerializer,
    AccountDeletionSerializer,
    AccountRestoreSerializer,
    CsrfTokenSerializer,
    DataExportSerializer,
    UserSerializer,
    UserUpdateSerializer,
)
from accounts.services.deletion import request_deletion
from accounts.services.export import request_export
from accounts.services.profile import update_profile
from accounts.services.restoration import discard_restore, pending_restore, restore_account
from core.authentication import enforce_csrf
from core.concurrency import ensure_not_stale
from core.errors import ApiError, ErrorCode
from core.idempotency import idempotent
from core.schema import IDEMPOTENCY_KEY, IF_UNMODIFIED_SINCE


@method_decorator(ensure_csrf_cookie, name="get")
class CsrfView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getCsrfToken", tags=["auth"], auth=[], responses={200: CsrfTokenSerializer}
    )
    def get(self, request: Request) -> Response:
        return Response({"csrf_token": get_token(request)})


class AccountRestoreView(APIView):
    """Pending restore of an account pending deletion (owner decision, 10-11-2026).

    Public: the only credential is the pending restore that a verified sign-in
    left in this server session. Unsafe methods check CSRF explicitly, since
    DRF only does it for authenticated sessions.
    """

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_scope = "account_restore"

    def initial(self, request: Request, *args: object, **kwargs: object) -> None:
        super().initial(request, *args, **kwargs)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            enforce_csrf(request._request)

    @extend_schema(
        operation_id="getAccountRestore",
        tags=["auth"],
        auth=[],
        responses={200: AccountRestoreSerializer},
    )
    def get(self, request: Request) -> Response:
        user = pending_restore(request)
        return Response(AccountRestoreSerializer({"purge_after": user.purge_after}).data)

    @extend_schema(
        operation_id="restoreAccount",
        tags=["auth"],
        auth=[],
        request=None,
        responses={200: UserSerializer},
    )
    def post(self, request: Request) -> Response:
        user = restore_account(request)
        return Response(UserSerializer(user).data)

    @extend_schema(
        operation_id="discardAccountRestore",
        tags=["auth"],
        auth=[],
        request=None,
        responses={204: None},
    )
    def delete(self, request: Request) -> Response:
        discard_restore(request)
        return Response(status=204)


class MeView(APIView):
    delete_has_body = True  # DELETE /me takes the confirmation body

    @extend_schema(operation_id="getMe", tags=["account"], responses={200: UserSerializer})
    def get(self, request: Request) -> Response:
        return Response(UserSerializer(request.user).data)

    @extend_schema(
        operation_id="updateMe",
        tags=["account"],
        parameters=[IF_UNMODIFIED_SINCE],
        request=UserUpdateSerializer,
        responses={200: UserSerializer},
    )
    def patch(self, request: Request) -> Response:
        serializer = UserUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        user = request.user
        ensure_not_stale(request, user, UserSerializer(user).data)
        update_profile(user, serializer.validated_data)
        return Response(UserSerializer(user).data)

    @extend_schema(
        operation_id="deleteMe",
        tags=["account"],
        request=AccountDeletionRequestSerializer,
        responses={202: AccountDeletionSerializer},
    )
    def delete(self, request: Request) -> Response:
        serializer = AccountDeletionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request_deletion(request, request.user, serializer.validated_data["confirm_email"])
        return Response(
            {"deleted_at": user.deleted_at, "purge_after": user.purge_after},
            status=202,
        )


class ExportRequestView(APIView):
    throttle_scope = "export"

    @extend_schema(
        operation_id="requestExport",
        tags=["account"],
        parameters=[IDEMPOTENCY_KEY],
        request=None,
        responses={202: DataExportSerializer},
    )
    @idempotent("requestExport")
    def post(self, request: Request) -> Response:
        export = request_export(request.user, request)
        export.refresh_from_db()
        return Response(DataExportSerializer(export).data, status=202)


class ExportDetailView(APIView):
    @extend_schema(
        operation_id="getExport",
        tags=["account"],
        responses={
            (200, "application/zip"): OpenApiResponse(OpenApiTypes.BINARY, description="Archive"),
            202: DataExportSerializer,
        },
    )
    def get(self, request: Request, id: str) -> Response | FileResponse:
        export = get_object_or_404(DataExport, id=id, user=request.user)
        if (
            export.status == ExportStatus.READY
            and export.expires_at
            and export.expires_at > timezone.now()
        ):
            path = Path(export.file_path)
            if path.is_file():
                return FileResponse(
                    path.open("rb"),
                    as_attachment=True,
                    filename=f"export-{export.created_at:%Y%m%d}.zip",
                    content_type="application/zip",
                )
        if export.status in (ExportStatus.READY, ExportStatus.EXPIRED):
            raise ApiError(410, ErrorCode.EXPORT_EXPIRED)
        return Response(DataExportSerializer(export).data, status=202)
