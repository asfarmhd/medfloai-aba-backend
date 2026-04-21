"""
Sync trigger endpoints — one per granularity.

The frontend picks the right one based on which page the user is on:
  Client list page  →  POST /api/clinics/<id>/sync/clients/
  Client detail page →  POST /api/clinics/<id>/clients/<client_id>/sync/
  Admin "rebuild all" →  POST /api/clinics/<id>/sync/

All three run the orchestrator inline in Phase 1 and return the SyncJob id;
the frontend polls GET /api/sync-jobs/<id>/ for progress.
"""
from __future__ import annotations

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.views import APIView

from clinics.permissions import require_clinic_membership
from core.decorators import handle_errors, verify_token
from core.responses import build_error, build_response

from centralreach.models import CentralReachClient, SyncJob
from centralreach.services.sync_orchestrator import SyncOrchestrator


def _job_response(job: SyncJob):
    http_status = (
        status.HTTP_200_OK if job.status != SyncJob.STATUS_FAILED
        else status.HTTP_502_BAD_GATEWAY
    )
    return build_response(
        {
            'sync_job_id': job.pk,
            'scope': job.scope,
            'status': job.status,
            'counts': job.counts,
            'error_count': len(job.errors or []),
        },
        status_code=http_status,
    )


class TriggerFullSyncView(APIView):
    """POST /api/clinics/<clinic_id>/sync/

    Rebuild everything: client roster + all per-client stages. Intended for
    admin use and the nightly scheduler — heavy, don't call from a page-level
    Refresh button.
    """

    @verify_token()
    @handle_errors
    def post(self, request, clinic_id: int):
        clinic = require_clinic_membership(request.user, clinic_id)
        job = SyncOrchestrator(clinic).run(
            trigger=SyncJob.TRIGGER_API,
            triggered_by=request.user,
        )
        return _job_response(job)


class TriggerClientsListSyncView(APIView):
    """POST /api/clinics/<clinic_id>/sync/clients/

    Refresh just the client roster. The Refresh button on the client-list page.
    No per-client fan-out — fast (~5 seconds).
    """

    @verify_token()
    @handle_errors
    def post(self, request, clinic_id: int):
        clinic = require_clinic_membership(request.user, clinic_id)
        job = SyncOrchestrator(clinic).sync_clients_list(
            trigger=SyncJob.TRIGGER_API,
            triggered_by=request.user,
        )
        return _job_response(job)


class TriggerClientSyncView(APIView):
    """POST /api/clinics/<clinic_id>/clients/<client_id>/sync/

    Refresh a single client's full detail — all 7 per-client stages for one
    client. The Refresh button on the client-detail page. ~5-10 seconds.
    """

    @verify_token()
    @handle_errors
    def post(self, request, clinic_id: int, client_id: int):
        clinic = require_clinic_membership(request.user, clinic_id)
        client = get_object_or_404(
            CentralReachClient, pk=client_id, clinic=clinic
        )
        job = SyncOrchestrator(clinic).sync_client(
            cr_client_id=client.cr_client_id,
            trigger=SyncJob.TRIGGER_API,
            triggered_by=request.user,
        )
        return _job_response(job)
