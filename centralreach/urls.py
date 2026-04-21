from django.urls import path

from .views import (
    AuthorizationListView,
    ClientDetailView,
    ClientListView,
    SyncJobDetailView,
    TriggerClientSyncView,
    TriggerClientsListSyncView,
    TriggerFullSyncView,
)


urlpatterns = [
    # --- Client data ----------------------------------------------------------
    path('clinics/<int:clinic_id>/clients/',
         ClientListView.as_view(), name='cr-client-list'),
    path('clinics/<int:clinic_id>/clients/<int:client_id>/',
         ClientDetailView.as_view(), name='cr-client-detail'),
    path('clinics/<int:clinic_id>/authorizations/',
         AuthorizationListView.as_view(), name='cr-auth-list'),

    # --- Sync triggers (three granularities) ---------------------------------
    # Full: admin / nightly scheduler
    path('clinics/<int:clinic_id>/sync/',
         TriggerFullSyncView.as_view(), name='cr-sync-full'),
    # List-only: client-list page's Refresh button
    path('clinics/<int:clinic_id>/sync/clients/',
         TriggerClientsListSyncView.as_view(), name='cr-sync-clients-list'),
    # Single client: client-detail page's Refresh button
    path('clinics/<int:clinic_id>/clients/<int:client_id>/sync/',
         TriggerClientSyncView.as_view(), name='cr-sync-client'),

    # --- Sync job polling (for progress UI) ----------------------------------
    path('sync-jobs/<int:job_id>/',
         SyncJobDetailView.as_view(), name='cr-sync-job-detail'),
]
