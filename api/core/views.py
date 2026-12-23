from django.conf import settings
from django.db import DatabaseError, connection
from django.http import FileResponse, Http404
from django.views import View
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


class SpaView(View):
    """Serve the dashboard's index.html for any non-API path so client-side routes deep-link."""

    def get(self, request, *args, **kwargs):
        index = settings.DASHBOARD_DIST / "index.html"
        if not index.is_file():
            raise Http404("Dashboard is not built. Run `npm run build` in dashboard/.")
        return FileResponse(open(index, "rb"), content_type="text/html")
