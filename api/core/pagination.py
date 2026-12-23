"""Keyset (cursor) pagination.

Offset pagination degrades linearly with page depth (`OFFSET 250000` still scans 250K rows)
and a `COUNT(*)` over a large log is a full scan. Keyset pagination remembers the sort keys
of the last row and asks for "rows after this", which a composite index answers directly.
See docs/performance.md, entry 3.
"""

import base64
import binascii
import json
from datetime import datetime

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import connection
from django.db.models import DateTimeField
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import BasePagination
from rest_framework.response import Response


class KeysetPagination(BasePagination):
    # All ascending or all descending; the last entry must be the unique primary key.
    ordering: tuple[str, ...] = ("id",)
    default_limit = 50
    max_limit = 200
    cursor_param = "cursor"
    limit_param = "limit"

    # ----- cursor codec -------------------------------------------------------------
    @staticmethod
    def encode_cursor(values: list) -> str:
        payload = [v.isoformat() if isinstance(v, datetime) else v for v in values]
        return base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()

    @staticmethod
    def decode_cursor(token: str) -> list:
        try:
            values = json.loads(base64.urlsafe_b64decode(token.encode()))
        except (binascii.Error, ValueError, UnicodeDecodeError) as exc:
            raise ValidationError({"cursor": "invalid cursor"}) from exc
        if not isinstance(values, list):
            raise ValidationError({"cursor": "invalid cursor"})
        return values

    # ----- helpers ------------------------------------------------------------------
    @property
    def _descending(self) -> bool:
        return self.ordering[0].startswith("-")

    @property
    def _fields(self) -> list[str]:
        return [f.lstrip("-") for f in self.ordering]

    def _limit(self, request) -> int:
        raw = request.query_params.get(self.limit_param)
        if raw is None:
            return self.default_limit
        try:
            limit = int(raw)
        except ValueError as exc:
            raise ValidationError({self.limit_param: "must be an integer"}) from exc
        if limit < 1:
            raise ValidationError({self.limit_param: "must be at least 1"})
        return min(limit, self.max_limit)

    def _coerce(self, model, values: list) -> list:
        if len(values) != len(self._fields):
            raise ValidationError({"cursor": "invalid cursor"})
        out = []
        for name, value in zip(self._fields, values, strict=True):
            field = model._meta.get_field(name)
            if isinstance(value, str) and "\x00" in value:
                # Postgres rejects NUL in text parameters with a DataError (500).
                raise ValidationError({"cursor": "invalid cursor"})
            try:
                if isinstance(field, DateTimeField):
                    value = datetime.fromisoformat(value)
                else:
                    value = field.to_python(value)
            except (TypeError, ValueError, DjangoValidationError) as exc:
                raise ValidationError({"cursor": "invalid cursor"}) from exc
            out.append(value)
        return out

    # ----- DRF hooks ----------------------------------------------------------------
    def paginate_queryset(self, queryset, request, view=None):
        self.request = request
        limit = self._limit(request)
        model = queryset.model
        token = request.query_params.get(self.cursor_param)
        if token:
            after = self._coerce(model, self.decode_cursor(token))
            qn = connection.ops.quote_name
            table = qn(model._meta.db_table)
            cols = ", ".join(f"{table}.{qn(model._meta.get_field(f).column)}" for f in self._fields)
            placeholders = ", ".join(["%s"] * len(after))
            op = "<" if self._descending else ">"
            # Row-value comparison: the planner turns this into a single index range scan
            # on the composite index, which a chain of OR'd conditions would not.
            queryset = queryset.extra(where=[f"({cols}) {op} ({placeholders})"], params=after)
        rows = list(queryset.order_by(*self.ordering)[: limit + 1])
        self.has_next = len(rows) > limit
        self.page = rows[:limit]
        return self.page

    def get_paginated_response(self, data):
        next_cursor = None
        if self.has_next:
            last = self.page[-1]
            next_cursor = self.encode_cursor([getattr(last, f) for f in self._fields])
        return Response({"results": data, "next_cursor": next_cursor})

    def get_paginated_response_schema(self, schema):
        return {
            "type": "object",
            "properties": {
                "results": schema,
                "next_cursor": {"type": "string", "nullable": True},
            },
        }


class MerchantPagination(KeysetPagination):
    ordering = ("name", "id")


class RequestPagination(KeysetPagination):
    ordering = ("-created_at", "-id")
