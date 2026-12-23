from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from core.pagination import RequestPagination
from merchants.models import Merchant

from . import services, stats
from .models import EnrichmentRequest
from .serializers import (
    BatchEnrichInputSerializer,
    ConfirmInputSerializer,
    DailyQuerySerializer,
    EnrichInputSerializer,
    EnrichmentRequestSerializer,
    OverviewQuerySerializer,
    UnmatchedQuerySerializer,
)


class EnrichView(APIView):
    def post(self, request):
        data = EnrichInputSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        row = services.enrich(
            data.validated_data["descriptor"],
            amount=data.validated_data.get("amount"),
            api_key=request.auth,
        )
        return Response(EnrichmentRequestSerializer(row).data, status=status.HTTP_201_CREATED)


class BatchEnrichView(APIView):
    def post(self, request):
        data = BatchEnrichInputSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        rows = services.enrich_batch(data.validated_data["descriptors"], api_key=request.auth)
        return Response(
            EnrichmentRequestSerializer(rows, many=True).data, status=status.HTTP_201_CREATED
        )


class RequestListView(ListAPIView):
    serializer_class = EnrichmentRequestSerializer
    pagination_class = RequestPagination

    def get_queryset(self):
        qs = EnrichmentRequest.objects.select_related("merchant__category")
        method = self.request.query_params.get("method")
        if method:
            if method not in EnrichmentRequest.Method.values:
                raise ValidationError(
                    {"method": f"must be one of {', '.join(EnrichmentRequest.Method.values)}"}
                )
            qs = qs.filter(method=method)
        return qs


class OverviewStatsView(APIView):
    def get(self, request):
        q = OverviewQuerySerializer(data=request.query_params)
        q.is_valid(raise_exception=True)
        return Response(stats.overview(q.validated_data.get("since")))


class DailyStatsView(APIView):
    def get(self, request):
        q = DailyQuerySerializer(data=request.query_params)
        q.is_valid(raise_exception=True)
        return Response(stats.daily(q.validated_data["days"]))


class UnmatchedStatsView(APIView):
    def get(self, request):
        q = UnmatchedQuerySerializer(data=request.query_params)
        q.is_valid(raise_exception=True)
        return Response(stats.top_unmatched(q.validated_data["limit"]))


class ConfirmView(APIView):
    def post(self, request, pk: int):
        data = ConfirmInputSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            result = services.confirm(pk, data.validated_data["merchant_id"])
        except EnrichmentRequest.DoesNotExist as exc:
            raise NotFound("enrichment request not found") from exc
        except Merchant.DoesNotExist as exc:
            raise NotFound("merchant not found") from exc
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(result)
