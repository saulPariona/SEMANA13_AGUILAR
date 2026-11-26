from rest_framework.pagination import LimitOffsetPagination, PageNumberPagination
from rest_framework.response import Response


class PaginacionCasos(PageNumberPagination):
    """PageNumberPagination por defecto: 10 ítems por página como máximo (?page=2&page_size=5)."""

    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 10

    def get_paginated_response(self, data):
        return Response(
            {
                "count": self.page.paginator.count,
                "total_pages": self.page.paginator.num_pages,
                "page": self.page.number,
                "links": {"next": self.get_next_link(), "previous": self.get_previous_link()},
                "results": data,
            }
        )

    def get_paginated_response_schema(self, schema):
        return {
            "type": "object",
            "properties": {
                "count": {"type": "integer", "example": 10},
                "total_pages": {"type": "integer", "example": 1},
                "page": {"type": "integer", "example": 1},
                "links": {
                    "type": "object",
                    "properties": {
                        "next": {"type": "string", "format": "uri", "nullable": True},
                        "previous": {"type": "string", "format": "uri", "nullable": True},
                    },
                },
                "results": schema,
            },
        }


class LimitOffsetCasos(LimitOffsetPagination):
    """LimitOffsetPagination para endpoints específicos (usuarios, órdenes): máximo 10."""

    default_limit = 10
    max_limit = 10
