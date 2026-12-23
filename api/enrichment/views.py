from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from core.pagination import RequestPagination

from . import services
from .models import EnrichmentRequest
from .serializers import (
    BatchEnrichInputSerializer,
    EnrichInputSerializer,
    EnrichmentRequestSerializer,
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
