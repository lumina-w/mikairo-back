from django.urls import path

from categories.views import CategoryDetailView, CategoryListView

urlpatterns = [
    path("categories", CategoryListView.as_view(), name="categories"),
    path("categories/<uuid:id>", CategoryDetailView.as_view(), name="category-detail"),
]
