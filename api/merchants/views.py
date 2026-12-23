from django.contrib.postgres.search import TrigramSimilarity
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.response import Response

from core.pagination import MerchantPagination

from .models import Merchant, MerchantAlias
from .serializers import MerchantDetailSerializer, MerchantSerializer

SEARCH_LIMIT = 20


def search_merchants(q: str, limit: int = SEARCH_LIMIT) -> list[Merchant]:
    """Top merchants by best-alias trigram similarity. Uses the GIN index via `%`."""
    q = q.replace("\x00", "").strip().upper()
    if not q:
        return []
    hits = (
        MerchantAlias.objects.filter(alias__trigram_similar=q)
        .annotate(score=TrigramSimilarity("alias", q))
        .select_related("merchant__category")
        .order_by("-score", "merchant_id")[: limit * 4]
    )
    seen: dict[int, Merchant] = {}
    for hit in hits:
        seen.setdefault(hit.merchant_id, hit.merchant)
        if len(seen) >= limit:
            break
    return list(seen.values())


class MerchantListView(ListAPIView):
    serializer_class = MerchantSerializer
    pagination_class = MerchantPagination
    queryset = Merchant.objects.select_related("category")

    def list(self, request, *args, **kwargs):
        q = request.query_params.get("q")
        if q:
            data = self.get_serializer(search_merchants(q), many=True).data
            return Response({"results": data, "next_cursor": None})
        return super().list(request, *args, **kwargs)


class MerchantDetailView(RetrieveAPIView):
    serializer_class = MerchantDetailSerializer
    queryset = Merchant.objects.select_related("category").prefetch_related("aliases")
