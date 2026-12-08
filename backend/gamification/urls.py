from django.urls import path

from gamification import views

urlpatterns = [
    path("wallet", views.WalletView.as_view(), name="wallet"),
    path(
        "wallet/transactions", views.CoinTransactionListView.as_view(), name="wallet-transactions"
    ),
    path(
        "store/streak-freezes/purchase", views.PurchaseFreezeView.as_view(), name="freeze-purchase"
    ),
    path("habits/<uuid:id>/streak-freeze", views.ApplyFreezeView.as_view(), name="freeze-apply"),
]
