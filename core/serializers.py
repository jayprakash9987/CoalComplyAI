from rest_framework import serializers
from .models import (AnomalyLog, AuditReport, ComplianceChecklistItem, ComplianceTrend,
                     CopilotChatLog, MineBlock, MineSector, SafetyAlert, TelemetryReading)


class MineBlockSerializer(serializers.ModelSerializer):
    open_alerts_count = serializers.SerializerMethodField()

    class Meta:
        model = MineBlock
        fields = ["id","name","code","region","state","operator","mine_type",
                  "compliance_score","status","active_workers","latitude","longitude","open_alerts_count"]

    def get_open_alerts_count(self, obj):
        return obj.alerts.filter(status__in=[SafetyAlert.Status.OPEN, SafetyAlert.Status.ACKNOWLEDGED]).count()


class MineSectorSerializer(serializers.ModelSerializer):
    mine_name = serializers.CharField(source="mine.name", read_only=True)
    mine_code = serializers.CharField(source="mine.code", read_only=True)
    zone_type_display = serializers.CharField(source="get_zone_type_display", read_only=True)

    class Meta:
        model = MineSector
        fields = ["id","mine","mine_name","mine_code","name","sector_code","zone_type","zone_type_display",
                  "coord_x","coord_y","coord_z","methane_ch4","carbon_monoxide_co","pm25","pm10",
                  "temperature_c","airflow_ms","risk_level","risk_score","updated_at"]


class TelemetryReadingSerializer(serializers.ModelSerializer):
    sector_code = serializers.CharField(source="sector.sector_code", read_only=True)
    label = serializers.SerializerMethodField()

    class Meta:
        model = TelemetryReading
        fields = ["id","sector","sector_code","timestamp","label","methane_ch4","carbon_monoxide_co","pm25","pm10","compliance_index"]

    def get_label(self, obj):
        return obj.timestamp.strftime("%H:%M")


class SafetyAlertSerializer(serializers.ModelSerializer):
    mine_name = serializers.CharField(source="mine.name", read_only=True)
    mine_code = serializers.CharField(source="mine.code", read_only=True)
    sector_name = serializers.CharField(source="sector.name", read_only=True)
    sector_code = serializers.CharField(source="sector.sector_code", read_only=True)
    category_display = serializers.CharField(source="get_category_display", read_only=True)
    created_at_formatted = serializers.SerializerMethodField()

    class Meta:
        model = SafetyAlert
        fields = ["id","alert_code","mine","mine_name","mine_code","sector","sector_name","sector_code",
                  "title","description","category","category_display","severity","status","dgms_reference",
                  "acknowledged_by","resolution_notes","created_at","created_at_formatted","resolved_at"]

    def get_created_at_formatted(self, obj):
        return obj.created_at.strftime("%d %b, %H:%M IST")


class ComplianceChecklistItemSerializer(serializers.ModelSerializer):
    mine_name = serializers.CharField(source="mine.name", read_only=True)
    mine_code = serializers.CharField(source="mine.code", read_only=True)
    last_audited_formatted = serializers.SerializerMethodField()

    class Meta:
        model = ComplianceChecklistItem
        fields = ["id","mine","mine_name","mine_code","standard_code","category","title","requirement",
                  "is_compliant","weight","evidence_notes","auditor_name","last_audited","last_audited_formatted"]

    def get_last_audited_formatted(self, obj):
        return obj.last_audited.strftime("%d %b %Y, %H:%M")


class AnomalyLogSerializer(serializers.ModelSerializer):
    mine_name = serializers.CharField(source="mine.name", read_only=True)
    sector_name = serializers.CharField(source="sector.name", read_only=True)
    sector_code = serializers.CharField(source="sector.sector_code", read_only=True)
    anomaly_type_display = serializers.CharField(source="get_anomaly_type_display", read_only=True)
    detected_at_formatted = serializers.SerializerMethodField()

    class Meta:
        model = AnomalyLog
        fields = ["id","anomaly_code","mine","mine_name","sector","sector_name","sector_code",
                  "anomaly_type","anomaly_type_display","severity","confidence_pct","predicted_failure_window",
                  "metric_label","metric_value","root_cause_summary","preventive_action",
                  "is_simulated","detected_at","detected_at_formatted"]

    def get_detected_at_formatted(self, obj):
        return obj.detected_at.strftime("%d %b, %H:%M IST")


class ComplianceTrendSerializer(serializers.ModelSerializer):
    class Meta:
        model = ComplianceTrend
        fields = ["id","month_label","month_order","jharia_score","korba_score","singrauli_score","national_benchmark"]


class AuditReportSerializer(serializers.ModelSerializer):
    mine_name = serializers.CharField(source="mine.name", read_only=True)

    class Meta:
        model = AuditReport
        fields = ["id","report_code","mine","mine_name","title","status","due_date"]


class CopilotChatLogSerializer(serializers.ModelSerializer):
    created_at_formatted = serializers.SerializerMethodField()

    class Meta:
        model = CopilotChatLog
        fields = ["id","role","content","provider_used","created_at","created_at_formatted"]

    def get_created_at_formatted(self, obj):
        return obj.created_at.strftime("%H:%M")
