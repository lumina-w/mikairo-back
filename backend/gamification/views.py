from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.idempotency import idempotent
from core.pagination import StandardCursorPagination
from core.schema import IDEMPOTENCY_KEY
from gamification.models import CoinTransaction
from gamification.serializers import (
    CoinTransactionSerializer,
    StreakFreezeAppliedSerializer,
    StreakFreezeApplySerializer,
    StreakFreezePurchaseSerializer,
    WalletSerializer,
)
from gamification.services.coins import apply_freeze, purchase_freeze, wallet
from tracking.services.logs import habit_of


class WalletView(APIView):
    @extend_schema(
        operation_id="getWallet", tags=["gamification"], responses={200: WalletSerializer}
    )
    def get(self, request: Request) -> Response:
        return Response(WalletSerializer(wallet(request.user)).data)


class TransactionPagination(StandardCursorPagination):
    ordering = ("-created_at", "-id")


class CoinTransactionListView(generics.ListAPIView):
    serializer_class = CoinTransactionSerializer
    pagination_class = TransactionPagination

    def get_queryset(self):
        user: Any = self.request.user
        return CoinTransaction.objects.filter(user=user)

    @extend_schema(operation_id="listCoinTransactions", tags=["gamification"])
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)


class PurchaseFreezeView(APIView):
    throttle_scope = "purchase"

    @extend_schema(
        operation_id="purchaseStreakFreeze",
        tags=["gamification"],
        parameters=[IDEMPOTENCY_KEY],
        request=None,
        responses={201: StreakFreezePurchaseSerializer},
    )
    @idempotent("purchaseStreakFreeze")
    def post(self, request: Request) -> Response:
        key = request.META.get("HTTP_IDEMPOTENCY_KEY", "")
        freeze = purchase_freeze(request.user, key)
        user: Any = request.user
        user.refresh_from_db()
        return Response(
            StreakFreezePurchaseSerializer({"freeze": freeze, "wallet": wallet(user)}).data,
            status=201,
        )


class ApplyFreezeView(APIView):
    @extend_schema(
        operation_id="applyStreakFreeze",
        tags=["gamification"],
        request=StreakFreezeApplySerializer,
        responses={200: StreakFreezeAppliedSerializer},
    )
    def post(self, request: Request, id: str) -> Response:
        habit = habit_of(request.user, id)
        data = StreakFreezeApplySerializer(data=request.data)
        data.is_valid(raise_exception=True)
        period, freeze, streak = apply_freeze(
            request.user, habit, data.validated_data["period_start"]
        )
        return Response(
            StreakFreezeAppliedSerializer(
                {"period": period, "freeze": freeze, "current_streak": streak}
            ).data
        )
