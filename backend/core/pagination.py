from rest_framework.pagination import CursorPagination, PageNumberPagination


class PagePagination(PageNumberPagination):
    """Small lists: `page` and `page_size` (max 100)."""

    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 100


class StandardCursorPagination(CursorPagination):
    """Large lists: opaque `cursor` and `limit` (max 200)."""

    page_size = 50
    page_size_query_param = "limit"
    max_page_size = 200
    ordering = ("-created_at", "-id")
