"""DRF API views for MineGuard AI."""

import random, uuid
from collections import defaultdict
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .ai_service import MineCopilotService
from .authz import has_role, mine_scope
from .models import (AnomalyLog, AuditReport, ComplianceChecklistItem, ComplianceTrend,
                     CopilotChatLog, MineBlock, MineSector, SafetyAlert, TelemetryReading,
                     UserProfile)
from .serializers import (AnomalyLogSerializer, ComplianceChecklistItemSerializer,
                           ComplianceTrendSerializer, CopilotChatLogSerializer,
                           MineBlockSerializer, MineSectorSerializer, SafetyAlertSerializer)


def build_kpi_summary(user) -> dict:
    mines = list(mine_scope(user))
    mine_ids = [mine.id for mine in mines]
    overall = round(sum(m.compliance_score for m in mines) / len(mines), 1) if mines else 0.0
    return {
        "overall_compliance": overall,
        "active_mines": len(mines),
        "critical_alerts": SafetyAlert.objects.filter(severity=SafetyAlert.Severity.CRITICAL,
            mine_id__in=mine_ids,
            status__in=[SafetyAlert.Status.OPEN, SafetyAlert.Status.ACKNOWLEDGED]).count(),
        "open_alerts": SafetyAlert.objects.filter(
            mine_id__in=mine_ids,
            status__in=[SafetyAlert.Status.OPEN, SafetyAlert.Status.ACKNOWLEDGED]).count(),
        "pending_audits": AuditReport.objects.filter(
            mine_id__in=mine_ids, status=AuditReport.Status.PENDING).count(),
        "active_workers": sum(m.active_workers for m in mines),
    }


def _build_telemetry_series(sector_id=None, user=None) -> dict:
    qs = TelemetryReading.objects.select_related("sector").filter(
        sector__mine__in=mine_scope(user)
    ).order_by("timestamp")
    if sector_id:
        qs = qs.filter(sector_id=sector_id)
    readings = list(qs)
    if sector_id:
        sliced = readings[-12:]
        labels = [r.timestamp.strftime("%H:%M") for r in sliced]
        ch4 = [round(r.methane_ch4, 2) for r in sliced]
        co = [round(r.carbon_monoxide_co, 1) for r in sliced]
        pm25 = [round(r.pm25, 1) for r in sliced]
        pm10 = [round(r.pm10, 1) for r in sliced]
    else:
        grouped = defaultdict(list)
        for r in readings:
            grouped[r.timestamp.strftime("%H:%M")].append(r)
        keys = list(grouped.keys())[-12:]
        labels = keys
        ch4 = [round(max(x.methane_ch4 for x in grouped[k]), 2) for k in keys]
        co = [round(sum(x.carbon_monoxide_co for x in grouped[k]) / len(grouped[k]), 1) for k in keys]
        pm25 = [round(sum(x.pm25 for x in grouped[k]) / len(grouped[k]), 1) for k in keys]
        pm10 = [round(sum(x.pm10 for x in grouped[k]) / len(grouped[k]), 1) for k in keys]
    trends = ComplianceTrend.objects.all()
    if user.is_superuser or has_role(user, UserProfile.Role.DGMS_AUTHORITY):
        serialized_trends = ComplianceTrendSerializer(trends, many=True).data
    else:
        assigned_mine = mine_scope(user).first()
        score_field = {
            "JHA": "jharia_score",
            "KOR": "korba_score",
            "SIN": "singrauli_score",
        }.get(assigned_mine.code[:3]) if assigned_mine else None
        serialized_trends = [
            {
                "month_label": item.month_label,
                "month_order": item.month_order,
                "jharia_score": getattr(item, score_field) if score_field == "jharia_score" else None,
                "korba_score": getattr(item, score_field) if score_field == "korba_score" else None,
                "singrauli_score": getattr(item, score_field) if score_field == "singrauli_score" else None,
                "national_benchmark": item.national_benchmark,
            }
            for item in trends
        ] if score_field else []
    return {"labels": labels, "methane_ch4": ch4, "carbon_monoxide_co": co,
            "pm25": pm25, "pm10": pm10, "compliance_trends": serialized_trends}


@api_view(["GET"])
def dashboard_summary_api(request):
    scoped_mines = mine_scope(request.user)
    mines = scoped_mines
    sectors = MineSector.objects.select_related("mine").filter(mine__in=scoped_mines)
    alerts = SafetyAlert.objects.select_related("mine", "sector").filter(
        mine__in=scoped_mines
    )[:25]
    sid = request.query_params.get("sector_id")
    sector_id = int(sid) if sid and sid.isdigit() else None
    return Response({"kpis": build_kpi_summary(request.user), "mines": MineBlockSerializer(mines, many=True).data,
                     "sectors": MineSectorSerializer(sectors, many=True).data,
                     "alerts": SafetyAlertSerializer(alerts, many=True).data,
                     "telemetry": _build_telemetry_series(sector_id=sector_id, user=request.user)})


@api_view(["GET"])
def telemetry_api(request):
    sid = request.query_params.get("sector_id")
    sector_id = int(sid) if sid and sid.isdigit() else None
    return Response(_build_telemetry_series(sector_id=sector_id, user=request.user))


@api_view(["GET"])
def alerts_list_api(request):
    alerts = SafetyAlert.objects.select_related("mine", "sector").filter(
        mine__in=mine_scope(request.user)
    )[:30]
    return Response({"alerts": SafetyAlertSerializer(alerts, many=True).data,
                     "kpis": build_kpi_summary(request.user)})


@api_view(["POST", "PATCH"])
def alert_action_api(request, pk):
    if not has_role(request.user, UserProfile.Role.MINE_SAFETY_OFFICER):
        return Response({"detail": "You do not have permission to change safety alerts."},
                        status=status.HTTP_403_FORBIDDEN)
    alert = get_object_or_404(
        SafetyAlert.objects.select_related("mine", "sector").filter(
            mine__in=mine_scope(request.user)
        ), pk=pk
    )
    action = str(request.data.get("action", "")).strip().upper()
    operator = str(request.data.get("acknowledged_by") or request.data.get("operator_name") or "Shift Safety Officer").strip()
    notes = str(request.data.get("resolution_notes", "")).strip()
    if action not in ("ACKNOWLEDGE", "RESOLVE"):
        return Response({"detail": "Expected ACKNOWLEDGE or RESOLVE."}, status=status.HTTP_400_BAD_REQUEST)
    if action == "ACKNOWLEDGE":
        alert.status = SafetyAlert.Status.ACKNOWLEDGED
        alert.acknowledged_by = operator
        if notes:
            alert.resolution_notes = notes
    else:
        alert.status = SafetyAlert.Status.RESOLVED
        alert.acknowledged_by = alert.acknowledged_by or operator
        alert.resolution_notes = notes or "Ventilation boosted & gas verified below CMR 2017 limit."
        alert.resolved_at = timezone.now()
        sector = alert.sector
        other_critical = sector.alerts.exclude(pk=alert.pk).filter(
            severity=SafetyAlert.Severity.CRITICAL,
            status__in=[SafetyAlert.Status.OPEN, SafetyAlert.Status.ACKNOWLEDGED]).exists()
        if not other_critical:
            sector.methane_ch4 = min(sector.methane_ch4, 0.52)
            sector.carbon_monoxide_co = min(sector.carbon_monoxide_co, 16.5)
            sector.airflow_ms = max(sector.airflow_ms, 2.2)
            sector.risk_score = min(sector.risk_score, 34)
            sector.save(update_fields=["methane_ch4","carbon_monoxide_co","airflow_ms","risk_score","updated_at"])
    alert.save()
    alert.sector.sync_risk_from_telemetry()
    alert.mine.recalculate_compliance()
    return Response({"alert": SafetyAlertSerializer(alert).data, "sector": MineSectorSerializer(alert.sector).data,
                     "mine": MineBlockSerializer(alert.mine).data,
                     "kpis": build_kpi_summary(request.user)})


@api_view(["GET"])
def checklist_list_api(request):
    mine_id = request.query_params.get("mine_id")
    items = ComplianceChecklistItem.objects.select_related("mine").filter(
        mine__in=mine_scope(request.user)
    )
    if mine_id and mine_id.isdigit():
        items = items.filter(mine_id=int(mine_id))
    return Response({"items": ComplianceChecklistItemSerializer(items, many=True).data,
                     "mines": MineBlockSerializer(mine_scope(request.user), many=True).data,
                     "kpis": build_kpi_summary(request.user)})


@api_view(["POST", "PATCH"])
def checklist_toggle_api(request, pk):
    if not has_role(
        request.user, UserProfile.Role.MINE_SAFETY_OFFICER, UserProfile.Role.INSPECTOR
    ):
        return Response({"detail": "You do not have permission to change checklist items."},
                        status=status.HTTP_403_FORBIDDEN)
    item = get_object_or_404(
        ComplianceChecklistItem.objects.select_related("mine").filter(
            mine__in=mine_scope(request.user)
        ), pk=pk
    )
    if "is_compliant" in request.data:
        item.is_compliant = bool(request.data.get("is_compliant"))
    elif "evidence_notes" not in request.data:
        item.is_compliant = not item.is_compliant
    if "evidence_notes" in request.data:
        item.evidence_notes = str(request.data.get("evidence_notes", "")).strip()
    if "auditor_name" in request.data and str(request.data.get("auditor_name")).strip():
        item.auditor_name = str(request.data.get("auditor_name")).strip()
    item.save()
    new_score = item.mine.recalculate_compliance()
    return Response({"item": ComplianceChecklistItemSerializer(item).data,
                     "mine": MineBlockSerializer(item.mine).data,
                     "recalculated_mine_score": new_score,
                     "kpis": build_kpi_summary(request.user)})


@api_view(["GET"])
def anomalies_list_api(request):
    return Response({"anomalies": AnomalyLogSerializer(AnomalyLog.objects.select_related(
                         "mine", "sector").filter(mine__in=mine_scope(request.user))[:30],
                         many=True).data,
                     "sectors": MineSectorSerializer(MineSector.objects.select_related(
                         "mine").filter(mine__in=mine_scope(request.user)), many=True).data,
                     "kpis": build_kpi_summary(request.user)})


@api_view(["POST"])
def simulate_spike_api(request):
    if not has_role(request.user, UserProfile.Role.MINE_SAFETY_OFFICER):
        return Response({"detail": "You do not have permission to simulate mine telemetry."},
                        status=status.HTTP_403_FORBIDDEN)
    sid = request.data.get("sector_id")
    if sid and str(sid).isdigit():
        sector = get_object_or_404(
            MineSector.objects.select_related("mine").filter(mine__in=mine_scope(request.user)),
            pk=int(sid),
        )
    else:
        sector = (MineSector.objects.select_related("mine")
                  .filter(mine__in=mine_scope(request.user))
                  .exclude(risk_level=MineSector.RiskLevel.CRITICAL).order_by("?").first()
                  or MineSector.objects.select_related("mine").filter(
                      mine__in=mine_scope(request.user)
                  ).first())
    if not sector:
        return Response({"detail": "No sectors found. Run seed_data first."}, status=status.HTTP_404_NOT_FOUND)
    spike_ch4 = round(random.uniform(1.48, 1.96), 2)
    spike_co = round(random.uniform(54.0, 78.0), 1)
    spike_pm25 = round(random.uniform(118.0, 168.0), 1)
    spike_pm10 = round(random.uniform(210.0, 295.0), 1)
    spike_air = round(random.uniform(0.75, 0.98), 2)
    sector.methane_ch4 = spike_ch4; sector.carbon_monoxide_co = spike_co
    sector.pm25 = spike_pm25; sector.pm10 = spike_pm10; sector.airflow_ms = spike_air
    sector.risk_level = MineSector.RiskLevel.CRITICAL; sector.risk_score = random.randint(89, 97)
    sector.save()
    now = timezone.now()
    TelemetryReading.objects.create(sector=sector, timestamp=now, methane_ch4=spike_ch4,
        carbon_monoxide_co=spike_co, pm25=spike_pm25, pm10=spike_pm10,
        compliance_index=max(42.0, round(sector.mine.compliance_score - 14.0, 1)))
    uid = uuid.uuid4().hex[:4].upper()
    alert = SafetyAlert.objects.create(alert_code=f"ALT-SIM-{uid}", mine=sector.mine, sector=sector,
        title=f"Live Methane & CO Spike ({spike_ch4}% CH₄ / {spike_co} ppm CO)",
        description=(f"Simulated IoT telemetry surge at {sector.name} ({sector.sector_code}). "
                     f"CH₄ crossed 1.25% CMR 2017 evacuation threshold."),
        category=SafetyAlert.Category.GAS_EXCEEDANCE, severity=SafetyAlert.Severity.CRITICAL,
        status=SafetyAlert.Status.OPEN, dgms_reference="CMR 2017 Reg. 153(2) & DGMS Tech Circular 04/2023",
        created_at=now)
    anomaly = AnomalyLog.objects.create(anomaly_code=f"ANM-SIM-{uid}", mine=sector.mine, sector=sector,
        anomaly_type=AnomalyLog.AnomalyType.METHANE_SURGE, severity=AnomalyLog.Severity.CRITICAL,
        confidence_pct=round(random.uniform(94.2, 98.8), 1), predicted_failure_window="Immediate (< 15 mins)",
        metric_label="CH₄ / CO Telemetry", metric_value=f"{spike_ch4}% CH₄ | {spike_co} ppm CO",
        root_cause_summary=(f"Barometric pressure drop + auxiliary fan obstruction in {sector.name} "
                            f"caused rapid methane pocket desorption."),
        preventive_action=(f"1. Trip non-FLP feeders in {sector.sector_code}. "
                           "2. Evacuate face crew. 3. Boost ventilation fan to > 2.0 m/s."),
        is_simulated=True, detected_at=now)
    sector.sync_risk_from_telemetry()
    sector.mine.recalculate_compliance()
    return Response({"anomaly": AnomalyLogSerializer(anomaly).data, "alert": SafetyAlertSerializer(alert).data,
                     "sector": MineSectorSerializer(sector).data, "mine": MineBlockSerializer(sector.mine).data,
                     "kpis": build_kpi_summary(request.user)}, status=status.HTTP_201_CREATED)


@api_view(["GET"])
def copilot_history_api(request):
    history = CopilotChatLog.objects.filter(
        Q(user=request.user) | Q(user__isnull=True, provider_used="system")
    )[:50]
    return Response({"messages": CopilotChatLogSerializer(history, many=True).data})


@api_view(["POST"])
def copilot_chat_api(request):
    message = str(request.data.get("message", "")).strip()
    if not message:
        return Response({"detail": "Message cannot be empty."}, status=status.HTTP_400_BAD_REQUEST)
    user_log = CopilotChatLog.objects.create(
        role=CopilotChatLog.Role.USER, content=message, provider_used="user", user=request.user
    )
    result = MineCopilotService().generate_reply(message, request.user)
    assistant_log = CopilotChatLog.objects.create(
        role=CopilotChatLog.Role.ASSISTANT, content=result["reply"],
        provider_used=result["provider"], user=request.user,
    )
    return Response({"user_message": CopilotChatLogSerializer(user_log).data,
                     "assistant_message": CopilotChatLogSerializer(assistant_log).data,
                     "provider": result["provider"]})


@api_view(["POST"])
def copilot_clear_api(request):
    CopilotChatLog.objects.filter(user=request.user).delete()
    return Response({"cleared": True})
