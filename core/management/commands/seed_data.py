"""Idempotent seed command for MineGuard AI."""
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from core.models import (AnomalyLog, AuditReport, ComplianceChecklistItem, ComplianceTrend,
                         CopilotChatLog, MineBlock, MineSector, SafetyAlert, TelemetryReading)


class Command(BaseCommand):
    help = "Seed MineGuard AI with realistic Indian coal mine data (idempotent)."

    @transaction.atomic
    def handle(self, *args, **options):
        now = timezone.now()
        mines_spec = [
            {"code":"JHA-04","name":"Jharia Coalfield Block-IV","region":"Dhanbad Basin","state":"Jharkhand",
             "operator":"Bharat Coking Coal Ltd. (BCCL)","mine_type":MineBlock.MineType.MIXED,"active_workers":640,
             "latitude":23.748,"longitude":86.414,"description":"High-gassy coking coal block."},
            {"code":"KOR-02","name":"Korba Gevra Mega-Block","region":"Hasdeo Arand Basin","state":"Chhattisgarh",
             "operator":"South Eastern Coalfields Ltd. (SECL)","mine_type":MineBlock.MineType.OPENCAST,"active_workers":520,
             "latitude":22.332,"longitude":82.587,"description":"High-capacity opencast benches."},
            {"code":"SIN-07","name":"Singrauli Jayant Block-VII","region":"Sonbhadra-Singrauli Belt","state":"Madhya Pradesh",
             "operator":"Northern Coalfields Ltd. (NCL)","mine_type":MineBlock.MineType.MIXED,"active_workers":485,
             "latitude":24.165,"longitude":82.668,"description":"Thermal coal complex."},
        ]
        mine_map = {}
        for spec in mines_spec:
            mine, _ = MineBlock.objects.update_or_create(code=spec["code"], defaults=spec)
            mine_map[spec["code"]] = mine

        sectors_spec = [
            {"sector_code":"JHA-S4","mine":mine_map["JHA-04"],"name":"Jharia Sector 4 - Seam IX Gallery",
             "zone_type":MineSector.ZoneType.UNDERGROUND_GALLERY,"coord_x":-5.2,"coord_y":-2.4,"coord_z":2.6,
             "methane_ch4":1.44,"carbon_monoxide_co":44.0,"pm25":68.0,"pm10":136.0,"temperature_c":34.8,
             "airflow_ms":1.12,"risk_level":MineSector.RiskLevel.CRITICAL,"risk_score":91},
            {"sector_code":"JHA-V1","mine":mine_map["JHA-04"],"name":"Jharia Main Ventilation Shaft-1",
             "zone_type":MineSector.ZoneType.VENTILATION_SHAFT,"coord_x":-2.6,"coord_y":1.5,"coord_z":-3.4,
             "methane_ch4":0.64,"carbon_monoxide_co":19.5,"pm25":42.0,"pm10":84.0,"temperature_c":31.2,
             "airflow_ms":2.65,"risk_level":MineSector.RiskLevel.COMPLIANT,"risk_score":28},
            {"sector_code":"JHA-B2","mine":mine_map["JHA-04"],"name":"Jharia West Opencast Bench-2",
             "zone_type":MineSector.ZoneType.OPENCAST_BENCH,"coord_x":-6.8,"coord_y":2.4,"coord_z":-1.5,
             "methane_ch4":0.86,"carbon_monoxide_co":29.0,"pm25":94.0,"pm10":172.0,"temperature_c":35.4,
             "airflow_ms":2.1,"risk_level":MineSector.RiskLevel.WARNING,"risk_score":62},
            {"sector_code":"KOR-E3","mine":mine_map["KOR-02"],"name":"Korba East Pit Bench-3",
             "zone_type":MineSector.ZoneType.OPENCAST_BENCH,"coord_x":1.8,"coord_y":2.6,"coord_z":4.2,
             "methane_ch4":0.34,"carbon_monoxide_co":14.0,"pm25":54.0,"pm10":110.0,"temperature_c":33.0,
             "airflow_ms":3.1,"risk_level":MineSector.RiskLevel.COMPLIANT,"risk_score":21},
            {"sector_code":"KOR-BZ","mine":mine_map["KOR-02"],"name":"Korba South Controlled Blast Zone",
             "zone_type":MineSector.ZoneType.BLAST_ZONE,"coord_x":4.6,"coord_y":0.6,"coord_z":2.4,
             "methane_ch4":0.78,"carbon_monoxide_co":34.5,"pm25":112.0,"pm10":208.0,"temperature_c":36.1,
             "airflow_ms":1.95,"risk_level":MineSector.RiskLevel.WARNING,"risk_score":68},
            {"sector_code":"KOR-H1","mine":mine_map["KOR-02"],"name":"Korba Central Dragline Ramp",
             "zone_type":MineSector.ZoneType.OPENCAST_BENCH,"coord_x":0.2,"coord_y":0.9,"coord_z":-1.8,
             "methane_ch4":0.29,"carbon_monoxide_co":11.5,"pm25":46.0,"pm10":92.0,"temperature_c":31.8,
             "airflow_ms":2.9,"risk_level":MineSector.RiskLevel.COMPLIANT,"risk_score":19},
            {"sector_code":"SIN-G2","mine":mine_map["SIN-07"],"name":"Singrauli Jayant Deep Gallery-2",
             "zone_type":MineSector.ZoneType.UNDERGROUND_GALLERY,"coord_x":5.4,"coord_y":-2.2,"coord_z":-3.2,
             "methane_ch4":0.92,"carbon_monoxide_co":54.0,"pm25":76.0,"pm10":148.0,"temperature_c":34.2,
             "airflow_ms":1.38,"risk_level":MineSector.RiskLevel.CRITICAL,"risk_score":86},
            {"sector_code":"SIN-V4","mine":mine_map["SIN-07"],"name":"Singrauli North Intake Shaft-4",
             "zone_type":MineSector.ZoneType.VENTILATION_SHAFT,"coord_x":3.0,"coord_y":2.3,"coord_z":-5.1,
             "methane_ch4":0.31,"carbon_monoxide_co":12.8,"pm25":36.0,"pm10":72.0,"temperature_c":30.4,
             "airflow_ms":2.85,"risk_level":MineSector.RiskLevel.COMPLIANT,"risk_score":22},
            {"sector_code":"SIN-B5","mine":mine_map["SIN-07"],"name":"Singrauli Crusher & Haulage Bench-5",
             "zone_type":MineSector.ZoneType.OPENCAST_BENCH,"coord_x":6.8,"coord_y":2.1,"coord_z":0.4,
             "methane_ch4":0.41,"carbon_monoxide_co":22.0,"pm25":88.0,"pm10":164.0,"temperature_c":33.9,
             "airflow_ms":2.5,"risk_level":MineSector.RiskLevel.COMPLIANT,"risk_score":33},
        ]
        sector_map = {}
        for spec in sectors_spec:
            sector, _ = MineSector.objects.update_or_create(sector_code=spec["sector_code"], defaults=spec)
            sector_map[spec["sector_code"]] = sector

        if TelemetryReading.objects.count() == 0:
            offsets = [-180,-160,-140,-120,-100,-80,-60,-40,-20,0]
            multipliers = [0.68,0.72,0.76,0.74,0.81,0.85,0.90,0.93,0.97,1.0]
            for sec in sector_map.values():
                for mins, mult in zip(offsets, multipliers):
                    TelemetryReading.objects.create(
                        sector=sec, timestamp=now+timedelta(minutes=mins),
                        methane_ch4=round(sec.methane_ch4*mult,2),
                        carbon_monoxide_co=round(sec.carbon_monoxide_co*mult,1),
                        pm25=round(sec.pm25*(0.82+0.18*mult),1),
                        pm10=round(sec.pm10*(0.82+0.18*mult),1),
                        compliance_index=round(92.0-sec.risk_score*0.25*mult,1))

        alerts_spec = [
            {"alert_code":"ALT-2026-101","mine":mine_map["JHA-04"],"sector":sector_map["JHA-S4"],
             "title":"Methane Exceedance Above 1.25% Evacuation Threshold",
             "description":"Telemetric methanometer at Jharia Sector 4 Seam IX recorded 1.44% CH₄ with airflow dipping to 1.12 m/s.",
             "category":SafetyAlert.Category.GAS_EXCEEDANCE,"severity":SafetyAlert.Severity.CRITICAL,
             "status":SafetyAlert.Status.OPEN,"dgms_reference":"CMR 2017 Reg. 153(2) & Reg. 166",
             "created_at":now-timedelta(minutes=18)},
            {"alert_code":"ALT-2026-102","mine":mine_map["SIN-07"],"sector":sector_map["SIN-G2"],
             "title":"CO Concentration Spike (54 ppm) in Deep Gallery-2",
             "description":"Spontaneous heating signature detected near pillar junction #14 in Singrauli Jayant Deep Gallery-2.",
             "category":SafetyAlert.Category.GAS_EXCEEDANCE,"severity":SafetyAlert.Severity.CRITICAL,
             "status":SafetyAlert.Status.OPEN,"dgms_reference":"CMR 2017 Reg. 136 / DGMS Tech Circular 09",
             "created_at":now-timedelta(minutes=42)},
            {"alert_code":"ALT-2026-103","mine":mine_map["KOR-02"],"sector":sector_map["KOR-BZ"],
             "title":"Pre-Blast Perimeter Geofence & PM10 Dust Surge",
             "description":"Haul truck #SECL-418 lingered inside 300m blast danger zone 9 mins before detonation.",
             "category":SafetyAlert.Category.BLAST_SAFETY,"severity":SafetyAlert.Severity.WARNING,
             "status":SafetyAlert.Status.ACKNOWLEDGED,"acknowledged_by":"R. K. Deshmukh (Overman)",
             "dgms_reference":"CMR 2017 Reg. 196 / Blast SOP-11","created_at":now-timedelta(hours=2,minutes=10)},
            {"alert_code":"ALT-2026-104","mine":mine_map["JHA-04"],"sector":sector_map["JHA-B2"],
             "title":"Haulage Bench PM2.5/PM10 Exceeds NAAQS Buffer",
             "description":"Particulate sensors on West Opencast Bench-2 recorded PM10 at 172 µg/m³.",
             "category":SafetyAlert.Category.DUST_EMISSION,"severity":SafetyAlert.Severity.WARNING,
             "status":SafetyAlert.Status.OPEN,"dgms_reference":"MoEFCC Environmental Clearance Condition VII",
             "created_at":now-timedelta(hours=3,minutes=25)},
            {"alert_code":"ALT-2026-105","mine":mine_map["KOR-02"],"sector":sector_map["KOR-E3"],
             "title":"Slope Radar Micro-Vibration Baseline Verified",
             "description":"Automated slope stability radar completed post-monsoon calibration with zero shear drift.",
             "category":SafetyAlert.Category.EQUIPMENT_FATIGUE,"severity":SafetyAlert.Severity.INFO,
             "status":SafetyAlert.Status.RESOLVED,"acknowledged_by":"S. Chatterjee (Safety Eng.)",
             "resolution_notes":"Calibration certificate uploaded to DGMS Shram Suvidha portal.",
             "created_at":now-timedelta(hours=9),"resolved_at":now-timedelta(hours=7)},
        ]
        for spec in alerts_spec:
            SafetyAlert.objects.update_or_create(alert_code=spec["alert_code"], defaults=spec)

        checklist_templates = [
            ("CMR-2017-153","CMR 2017","Continuous Methane & Airflow Telemonitoring",
             "Maintain CH₄ below 1.25% and intake airway velocity ≥ 1.5 m/s across all underground faces.",
             15,False,"Seam IX auxiliary booster damper awaiting secondary seal check."),
            ("CMR-2017-136","CMR 2017","Spontaneous Heating & CO Early-Warning Sampling",
             "Weekly Graham's Ratio gas chromatography and continuous CO monitoring < 50 ppm.",15,True,"CO telemetry linked to surface SCADA."),
            ("CMR-2017-144","CMR 2017","Stone-Dust Barrier & Flameproof Enclosure Audit",
             "100% FLP certification on underground switchgear and active stone-dust dispersion trays.",12,True,"Verified by Electrical Inspector 18 Nov 2026."),
            ("DGMS-CIR-04","DGMS Circulars","Strata Control & Roof-Bolting Pull-Test Logs",
             "10% random anchorage pull tests and RMR strata stability charts uploaded.",12,True,"Pull-test register signed by Mine Manager."),
            ("DGMS-CIR-11","DGMS Circulars","HEMM Proximity Warning & Operator Fatigue Telemetry",
             "Collision-avoidance radar and cabin fatigue cameras active on dumpers > 60T.",12,False,"2 haulage units pending firmware recalibration."),
            ("EC-MOEF-07","Environmental Clearance","CAAQMS Dust Suppression & Mist Cannon Coverage",
             "Keep PM10 within 100 µg/m³ at mine boundary via automated fogger activation.",12,True,"CAAQMS feed synced with CPCB portal."),
            ("EC-MOEF-14","Environmental Clearance","Mine Water ETP Discharge & Zero-Liquid-Discharge",
             "Verify sedimentation pond pH (6.5–8.5) and oil-grease trap logbooks before discharge.",10,True,"ETP sensor telemetry nominal (pH 7.2)."),
            ("BLAST-SOP-11","Blast Safety Protocols","300m Danger Zone Evacuation & Seismograph Check",
             "Enforce siren clearance, RFID headcount verification, and PPV < 5 mm/s near habitations.",12,True,"RFID geofence perimeter check passed on latest blast."),
        ]
        for mine in mine_map.values():
            for code, cat, title, req, weight, default_ok, note in checklist_templates:
                is_ok = default_ok
                if mine.code == "KOR-02" and code == "CMR-2017-153":
                    is_ok = True
                if mine.code == "SIN-07" and code == "CMR-2017-136":
                    is_ok = False
                ComplianceChecklistItem.objects.update_or_create(mine=mine, standard_code=code, defaults={
                    "category":cat,"title":title,"requirement":req,"weight":weight,
                    "is_compliant":is_ok,"evidence_notes":note,"auditor_name":"A. K. Verma (DGMS Nodal Officer)"})

        anomalies_spec = [
            {"anomaly_code":"ANM-2026-901","mine":mine_map["JHA-04"],"sector":sector_map["JHA-S4"],
             "anomaly_type":AnomalyLog.AnomalyType.METHANE_SURGE,"severity":AnomalyLog.Severity.CRITICAL,
             "confidence_pct":96.4,"predicted_failure_window":"45 mins","metric_label":"CH₄ Concentration","metric_value":"1.44% vol",
             "root_cause_summary":"Barometric pressure drop -4.2 hPa with 32% reduction in brattice airflow in Seam IX.",
             "preventive_action":"Isolate non-FLP power bus, evacuate Seam IX face crew, engage standby booster fan.",
             "is_simulated":False,"detected_at":now-timedelta(minutes=22)},
            {"anomaly_code":"ANM-2026-902","mine":mine_map["SIN-07"],"sector":sector_map["SIN-G2"],
             "anomaly_type":AnomalyLog.AnomalyType.CO_SPIKE,"severity":AnomalyLog.Severity.CRITICAL,
             "confidence_pct":94.1,"predicted_failure_window":"1.5 hrs","metric_label":"Carbon Monoxide","metric_value":"54.0 ppm",
             "root_cause_summary":"Rising CO/O₂ deficiency indicates early-stage coal oxidation behind goaf seal #14.",
             "preventive_action":"Inject nitrogen inertization curtain and perform thermal IR scan of stopping wall.",
             "is_simulated":False,"detected_at":now-timedelta(minutes=55)},
            {"anomaly_code":"ANM-2026-903","mine":mine_map["KOR-02"],"sector":sector_map["KOR-BZ"],
             "anomaly_type":AnomalyLog.AnomalyType.UNAUTHORIZED_ZONE_ENTRY,"severity":AnomalyLog.Severity.HIGH,
             "confidence_pct":91.8,"predicted_failure_window":"Pre-Blast Window","metric_label":"Geofence Breach","metric_value":"1 HEMM Unit",
             "root_cause_summary":"UWB transponder on dumper SECL-418 entered blast Exclusion Ring-B during arming phase.",
             "preventive_action":"Hold shot-firer interlock until RFID muster verifies 0 personnel inside 300m.",
             "is_simulated":False,"detected_at":now-timedelta(hours=2,minutes=15)},
            {"anomaly_code":"ANM-2026-904","mine":mine_map["JHA-04"],"sector":sector_map["JHA-V1"],
             "anomaly_type":AnomalyLog.AnomalyType.EQUIPMENT_FATIGUE,"severity":AnomalyLog.Severity.MODERATE,
             "confidence_pct":88.6,"predicted_failure_window":"18 hrs","metric_label":"Bearing Vibration","metric_value":"7.8 mm/s RMS",
             "root_cause_summary":"Harmonic FFT on Main Exhaust Fan-1 drive-end bearing indicates early inner-race spalling.",
             "preventive_action":"Schedule grease replenishment and switch to redundant Fan-1B during night shift.",
             "is_simulated":False,"detected_at":now-timedelta(hours=4,minutes=40)},
        ]
        for spec in anomalies_spec:
            AnomalyLog.objects.update_or_create(anomaly_code=spec["anomaly_code"], defaults=spec)

        for label, order, jha, kor, sin, bench in [
            ("Jun 2026",1,71.4,83.2,76.5,80.0),("Jul 2026",2,73.8,85.0,78.1,80.5),
            ("Aug 2026",3,72.5,86.4,79.8,81.0),("Sep 2026",4,76.2,88.1,80.4,81.5),
            ("Oct 2026",5,78.9,89.6,82.0,82.0),("Nov 2026",6,75.4,91.2,79.2,82.5)]:
            ComplianceTrend.objects.update_or_create(month_label=label, defaults={
                "month_order":order,"jharia_score":jha,"korba_score":kor,"singrauli_score":sin,"national_benchmark":bench})

        for code, mine, title, stat, days in [
            ("DGMS-AUD-2026-01",mine_map["JHA-04"],"Form-I Monthly Methane & Ventilation Return (Jharia Block-IV)",AuditReport.Status.PENDING,3),
            ("DGMS-AUD-2026-02",mine_map["SIN-07"],"Spontaneous Heating & Goaf Seal Integrity Report (Singrauli)",AuditReport.Status.PENDING,5),
            ("DGMS-AUD-2026-03",mine_map["KOR-02"],"Quarterly HEMM Slope Stability & Blast Vibration Dossier",AuditReport.Status.PENDING,8),
            ("DGMS-AUD-2026-04",mine_map["KOR-02"],"MoEFCC Half-Yearly Environmental Clearance Compliance",AuditReport.Status.SUBMITTED,-4)]:
            AuditReport.objects.update_or_create(report_code=code, defaults={
                "mine":mine,"title":title,"status":stat,"due_date":(now+timedelta(days=days)).date()})

        if CopilotChatLog.objects.count() == 0:
            CopilotChatLog.objects.create(role=CopilotChatLog.Role.ASSISTANT, provider_used="system",
                content=("### MineCopilot Online — Live Telemetry Grounded\n"
                         "Monitoring **Jharia Block-IV**, **Korba Gevra**, and **Singrauli Jayant** under **CMR 2017** & **DGMS** norms. "
                         "Ask me about methane risks, ventilation checks, or draft a statutory incident report."))

        for sec in sector_map.values():
            sec.sync_risk_from_telemetry()
        for mine in mine_map.values():
            mine.recalculate_compliance()

        self.stdout.write(self.style.SUCCESS(
            "Successfully seeded MineGuard AI — Jharia, Korba, Singrauli blocks, 9 3D sectors, telemetry, alerts, DGMS checklist & anomalies."))
