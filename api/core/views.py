from django.db import DatabaseError, connection
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthView(APIView):
    authentication_classes = []
    permission_classes = []

    def get(self, request):
        try:
            with connection.cursor() as cur:
                cur.execute("SELECT 1")
        except DatabaseError:
            return Response(
                {"status": "degraded", "database": "error"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({"status": "ok", "database": "ok"})


class WhoAmIView(APIView):
    """Lets a client (the dashboard) check that its stored key is valid."""

    def get(self, request):
        return Response({"key": request.auth.prefix, "name": request.auth.name})
