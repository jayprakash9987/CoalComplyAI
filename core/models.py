"""Database models for MineGuard AI."""

from django.db import models
from django.conf import settings
from django.utils import timezone


class MineBlock(models.Model):
    class MineType(models.TextChoices):
        OPENCAST = "OPENCAST", "Opencast"
        UNDERGROUND = "UNDERGROUND", "Underground"
        MIXED = "MIXED", "Mixed"

    class Status(models.TextChoices):
        COMPLIANT = "COMPLIANT", "Compliant"
        WARNING = "WARNING", "Warning"
        CRITICAL = "CRITICAL", "Critical"

    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=24, unique=True)
    region = models.CharField(max_length=80)
    state = models.CharField(max_length=60)
    operator = models.CharField(max_length=120, default="Coal India Ltd.")
    mine_type = models.CharField(max_length=20, choices=MineType.choices, default=MineType.MIXED)
    compliance_score = models.FloatField(default=85.0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.COMPLIANT)
    active_workers = models.IntegerField(default=450)
    latitude = models.FloatField(default=23.79)
    longitude = models.FloatField(default=86.43)
    description = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.code})"

    def recalculate_compliance(self):
        items = list(self.checklist_items.all())
        if items:
            total_weight = sum(i.weight for i in items) or 1
            earned_weight = sum(i.weight for i in items if i.is_compliant)
            checklist_score = (earned_weight / total_weight) * 100.0
        else:
            checklist_score = 100.0

        open_critical = self.alerts.filter(
            status__in=[SafetyAlert.Status.OPEN, SafetyAlert.Status.ACKNOWLEDGED],
            severity=SafetyAlert.Severity.CRITICAL,
        ).count()
        open_warning = self.alerts.filter(
            status__in=[SafetyAlert.Status.OPEN, SafetyAlert.Status.ACKNOWLEDGED],
            severity=SafetyAlert.Severity.WARNING,
        ).count()

        penalty = min(30.0, open_critical * 6.5 + open_warning * 2.5)
        score = round(max(0.0, min(100.0, checklist_score - penalty)), 1)
        self.compliance_score = score
        if open_critical > 0 or score < 65.0:
            self.status = self.Status.CRITICAL
        elif open_warning > 0 or score < 82.0:
            self.status = self.Status.WARNING
        else:
            self.status = self.Status.COMPLIANT
        self.save(update_fields=["compliance_score", "status", "updated_at"])
        return score


class UserProfile(models.Model):
    class Role(models.TextChoices):
        MINE_SAFETY_OFFICER = "MINE_SAFETY_OFFICER", "Mine Safety Officer"
        INSPECTOR = "INSPECTOR", "Inspector"
        CONTRACTOR = "CONTRACTOR", "Contractor"
        SUBSIDIARY_MANAGEMENT = "SUBSIDIARY_MANAGEMENT", "Subsidiary Management"
        DGMS_AUTHORITY = "DGMS_AUTHORITY", "DGMS Authority"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending approval"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="account_profile"
    )
    phone_number = models.CharField(max_length=24)
    organization = models.CharField(max_length=180)
    requested_mine = models.CharField(max_length=180, blank=True)
    assigned_mine = models.ForeignKey(
        MineBlock, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_users"
    )
    role = models.CharField(max_length=32, choices=Role.choices, blank=True)
    requested_role = models.CharField(max_length=32, choices=Role.choices, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    email_verified = models.BooleanField(default=False)
    must_change_password = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.email} ({self.get_status_display()})"


class AccountAuditLog(models.Model):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="account_actions",
    )
    subject = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="account_events",
    )
    event = models.CharField(max_length=48, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.event} @ {self.created_at:%Y-%m-%d %H:%M}"


class MineSector(models.Model):
    class ZoneType(models.TextChoices):
        OPENCAST_BENCH = "OPENCAST_BENCH", "Opencast Bench"
        UNDERGROUND_GALLERY = "UNDERGROUND_GALLERY", "Underground Gallery"
        VENTILATION_SHAFT = "VENTILATION_SHAFT", "Ventilation Shaft"
        BLAST_ZONE = "BLAST_ZONE", "Controlled Blast Zone"

    class RiskLevel(models.TextChoices):
        COMPLIANT = "COMPLIANT", "Compliant"
        WARNING = "WARNING", "Warning"
        CRITICAL = "CRITICAL", "Critical"

    mine = models.ForeignKey(MineBlock, on_delete=models.CASCADE, related_name="sectors")
    name = models.CharField(max_length=120)
    sector_code = models.CharField(max_length=32, unique=True)
    zone_type = models.CharField(max_length=30, choices=ZoneType.choices, default=ZoneType.OPENCAST_BENCH)
    coord_x = models.FloatField(default=0.0)
    coord_y = models.FloatField(default=0.0)
    coord_z = models.FloatField(default=0.0)
    methane_ch4 = models.FloatField(default=0.35)
    carbon_monoxide_co = models.FloatField(default=12.0)
    pm25 = models.FloatField(default=38.0)
    pm10 = models.FloatField(default=74.0)
    temperature_c = models.FloatField(default=31.5)
    airflow_ms = models.FloatField(default=2.4)
    risk_level = models.CharField(max_length=20, choices=RiskLevel.choices, default=RiskLevel.COMPLIANT)
    risk_score = models.IntegerField(default=22)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["mine__name", "sector_code"]

    def __str__(self):
        return f"{self.sector_code} - {self.name}"

    def sync_risk_from_telemetry(self):
        has_critical = self.alerts.filter(
            status__in=[SafetyAlert.Status.OPEN, SafetyAlert.Status.ACKNOWLEDGED],
            severity=SafetyAlert.Severity.CRITICAL,
        ).exists()
        has_warning = self.alerts.filter(
            status__in=[SafetyAlert.Status.OPEN, SafetyAlert.Status.ACKNOWLEDGED],
            severity=SafetyAlert.Severity.WARNING,
        ).exists()

        if self.methane_ch4 >= 1.25 or self.carbon_monoxide_co >= 50.0 or self.airflow_ms < 1.0 or has_critical:
            self.risk_level = self.RiskLevel.CRITICAL
            self.risk_score = max(self.risk_score, 84)
        elif self.methane_ch4 >= 0.75 or self.carbon_monoxide_co >= 25.0 or self.airflow_ms < 1.5 or has_warning:
            self.risk_level = self.RiskLevel.WARNING
            self.risk_score = max(48, min(78, self.risk_score))
        else:
            self.risk_level = self.RiskLevel.COMPLIANT
            self.risk_score = min(38, self.risk_score)
        self.save(update_fields=["risk_level", "risk_score", "updated_at"])


class TelemetryReading(models.Model):
    sector = models.ForeignKey(MineSector, on_delete=models.CASCADE, related_name="telemetry_readings")
    timestamp = models.DateTimeField(default=timezone.now, db_index=True)
    methane_ch4 = models.FloatField()
    carbon_monoxide_co = models.FloatField()
    pm25 = models.FloatField()
    pm10 = models.FloatField()
    compliance_index = models.FloatField(default=88.0)

    class Meta:
        ordering = ["timestamp"]

    def __str__(self):
        return f"{self.sector.sector_code} @ {self.timestamp:%H:%M}"


class SafetyAlert(models.Model):
    class Category(models.TextChoices):
        GAS_EXCEEDANCE = "GAS_EXCEEDANCE", "Gas Exceedance (CH4/CO)"
        VENTILATION = "VENTILATION", "Ventilation Deficit"
        EQUIPMENT_FATIGUE = "EQUIPMENT_FATIGUE", "Equipment Fatigue"
        UNAUTHORIZED_ENTRY = "UNAUTHORIZED_ENTRY", "Unauthorized Zone Entry"
        BLAST_SAFETY = "BLAST_SAFETY", "Blast Safety Breach"
        DUST_EMISSION = "DUST_EMISSION", "Particulate Dust Exceedance"

    class Severity(models.TextChoices):
        CRITICAL = "CRITICAL", "Critical"
        WARNING = "WARNING", "Warning"
        INFO = "INFO", "Info"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        ACKNOWLEDGED = "ACKNOWLEDGED", "Acknowledged"
        RESOLVED = "RESOLVED", "Resolved"

    alert_code = models.CharField(max_length=32, unique=True)
    mine = models.ForeignKey(MineBlock, on_delete=models.CASCADE, related_name="alerts")
    sector = models.ForeignKey(MineSector, on_delete=models.CASCADE, related_name="alerts")
    title = models.CharField(max_length=180)
    description = models.TextField()
    category = models.CharField(max_length=30, choices=Category.choices, default=Category.GAS_EXCEEDANCE)
    severity = models.CharField(max_length=20, choices=Severity.choices, default=Severity.WARNING)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    dgms_reference = models.CharField(max_length=120, default="CMR 2017 Reg. 153 / DGMS Circular")
    acknowledged_by = models.CharField(max_length=80, blank=True)
    resolution_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"[{self.severity}] {self.alert_code}: {self.title}"


class ComplianceChecklistItem(models.Model):
    class Category(models.TextChoices):
        CMR_2017 = "CMR 2017", "CMR 2017"
        DGMS_CIRCULARS = "DGMS Circulars", "DGMS Circulars"
        ENVIRONMENTAL_CLEARANCE = "Environmental Clearance", "Environmental Clearance"
        BLAST_SAFETY = "Blast Safety Protocols", "Blast Safety Protocols"

    mine = models.ForeignKey(MineBlock, on_delete=models.CASCADE, related_name="checklist_items")
    standard_code = models.CharField(max_length=40)
    category = models.CharField(max_length=40, choices=Category.choices)
    title = models.CharField(max_length=180)
    requirement = models.TextField()
    is_compliant = models.BooleanField(default=False)
    weight = models.IntegerField(default=10)
    evidence_notes = models.TextField(blank=True)
    auditor_name = models.CharField(max_length=80, default="DGMS Regional Inspector")
    last_audited = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["mine__name", "category", "standard_code"]
        unique_together = [("mine", "standard_code")]

    def __str__(self):
        return f"{self.mine.code} | {self.standard_code}"


class AnomalyLog(models.Model):
    class AnomalyType(models.TextChoices):
        METHANE_SURGE = "METHANE_SURGE", "Methane Surge"
        CO_SPIKE = "CO_SPIKE", "Carbon Monoxide Spike"
        EQUIPMENT_FATIGUE = "EQUIPMENT_FATIGUE", "Equipment Fatigue"
        UNAUTHORIZED_ZONE_ENTRY = "UNAUTHORIZED_ZONE_ENTRY", "Unauthorized Zone Entry"
        VENTILATION_DROP = "VENTILATION_DROP", "Ventilation Airflow Drop"

    class Severity(models.TextChoices):
        CRITICAL = "CRITICAL", "Critical"
        HIGH = "HIGH", "High"
        MODERATE = "MODERATE", "Moderate"

    anomaly_code = models.CharField(max_length=32, unique=True)
    mine = models.ForeignKey(MineBlock, on_delete=models.CASCADE, related_name="anomalies")
    sector = models.ForeignKey(MineSector, on_delete=models.CASCADE, related_name="anomalies")
    anomaly_type = models.CharField(max_length=36, choices=AnomalyType.choices)
    severity = models.CharField(max_length=20, choices=Severity.choices)
    confidence_pct = models.FloatField(default=92.5)
    predicted_failure_window = models.CharField(max_length=48, default="4.0 hrs")
    metric_label = models.CharField(max_length=64, default="CH4 Concentration")
    metric_value = models.CharField(max_length=64, default="1.45% vol")
    root_cause_summary = models.TextField()
    preventive_action = models.TextField()
    is_simulated = models.BooleanField(default=False)
    detected_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-detected_at"]

    def __str__(self):
        return f"{self.anomaly_code} ({self.severity})"


class ComplianceTrend(models.Model):
    month_label = models.CharField(max_length=24, unique=True)
    month_order = models.IntegerField(default=1)
    jharia_score = models.FloatField()
    korba_score = models.FloatField()
    singrauli_score = models.FloatField()
    national_benchmark = models.FloatField(default=82.0)

    class Meta:
        ordering = ["month_order"]

    def __str__(self):
        return self.month_label


class AuditReport(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SUBMITTED = "SUBMITTED", "Submitted"
        APPROVED = "APPROVED", "Approved"

    report_code = models.CharField(max_length=32, unique=True)
    mine = models.ForeignKey(MineBlock, on_delete=models.CASCADE, related_name="audit_reports")
    title = models.CharField(max_length=180)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    due_date = models.DateField()

    class Meta:
        ordering = ["due_date"]

    def __str__(self):
        return f"{self.report_code} - {self.title}"


class CopilotChatLog(models.Model):
    class Role(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"

    role = models.CharField(max_length=16, choices=Role.choices)
    content = models.TextField()
    provider_used = models.CharField(max_length=32, default="offline")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="copilot_messages",
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"[{self.role}] {self.content[:48]}"
