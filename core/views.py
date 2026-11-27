"""Template views for MineGuard AI pages."""
import json
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import render
from .api_views import build_kpi_summary
from .authz import mine_scope
from .authz import has_role
from .models import (AnomalyLog, ComplianceChecklistItem, CopilotChatLog, MineBlock,
                     MineSector, SafetyAlert, UserProfile)
from .serializers import (AnomalyLogSerializer, ComplianceChecklistItemSerializer, CopilotChatLogSerializer,
                           MineBlockSerializer, MineSectorSerializer, SafetyAlertSerializer)


@login_required
def dashboard_view(request):
    scoped_mines = mine_scope(request.user)
    kpis = build_kpi_summary(request.user)
    mines = scoped_mines
    sectors = MineSector.objects.select_related("mine").filter(mine__in=scoped_mines)
    alerts = SafetyAlert.objects.select_related("mine", "sector").filter(
        mine__in=scoped_mines
    )[:20]
    return render(request, "core/dashboard.html", {
        "active_nav": "dashboard", "kpis": kpis,
        "mines_json": json.dumps(MineBlockSerializer(mines, many=True).data),
        "sectors_json": json.dumps(MineSectorSerializer(sectors, many=True).data),
        "alerts_json": json.dumps(SafetyAlertSerializer(alerts, many=True).data),
        "kpis_json": json.dumps(kpis),
        "can_manage_alerts": has_role(request.user, UserProfile.Role.MINE_SAFETY_OFFICER),
        "can_simulate": has_role(request.user, UserProfile.Role.MINE_SAFETY_OFFICER),
    })


@login_required
def governance_view(request):
    scoped_mines = mine_scope(request.user)
    kpis = build_kpi_summary(request.user)
    mines = scoped_mines
    items = ComplianceChecklistItem.objects.select_related("mine").filter(
        mine__in=scoped_mines
    )
    return render(request, "core/governance.html", {
        "active_nav": "governance", "kpis": kpis,
        "mines_json": json.dumps(MineBlockSerializer(mines, many=True).data),
        "checklist_json": json.dumps(ComplianceChecklistItemSerializer(items, many=True).data),
        "kpis_json": json.dumps(kpis),
        "can_edit_checklist": has_role(
            request.user, UserProfile.Role.MINE_SAFETY_OFFICER, UserProfile.Role.INSPECTOR
        ),
    })


@login_required
def risk_analytics_view(request):
    scoped_mines = mine_scope(request.user)
    kpis = build_kpi_summary(request.user)
    mines = scoped_mines
    sectors = MineSector.objects.select_related("mine").filter(mine__in=scoped_mines)
    anomalies = AnomalyLog.objects.select_related("mine", "sector").filter(
        mine__in=scoped_mines
    )[:30]
    return render(request, "core/risk_analytics.html", {
        "active_nav": "risk_analytics", "kpis": kpis,
        "mines_json": json.dumps(MineBlockSerializer(mines, many=True).data),
        "sectors_json": json.dumps(MineSectorSerializer(sectors, many=True).data),
        "anomalies_json": json.dumps(AnomalyLogSerializer(anomalies, many=True).data),
        "kpis_json": json.dumps(kpis),
        "can_simulate": has_role(request.user, UserProfile.Role.MINE_SAFETY_OFFICER),
    })


@login_required
def copilot_view(request):
    kpis = build_kpi_summary(request.user)
    history = CopilotChatLog.objects.filter(
        Q(user=request.user) | Q(user__isnull=True, provider_used="system")
    )[:50]
    return render(request, "core/copilot.html", {
        "active_nav": "copilot", "kpis": kpis,
        "history_json": json.dumps(CopilotChatLogSerializer(history, many=True).data),
    })
