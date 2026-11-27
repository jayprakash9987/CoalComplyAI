"""Modular AI Service for MineCopilot — Gemini, OpenAI, and deterministic offline SQLite fallback."""

import json
import logging
from typing import Any

from django.conf import settings
from django.utils import timezone

from .authz import mine_scope
from .models import AnomalyLog, AuditReport, ComplianceChecklistItem, MineBlock, MineSector, SafetyAlert

logger = logging.getLogger(__name__)


def build_live_mine_context(user) -> dict:
    scoped_mines = mine_scope(user)
    mines = list(scoped_mines.values(
        "code","name","state","mine_type","compliance_score","status","active_workers"
    ))
    sectors = list(MineSector.objects.filter(mine__in=scoped_mines).select_related("mine").values(
        "sector_code","name","mine__name","mine__code","zone_type",
        "methane_ch4","carbon_monoxide_co","pm25","pm10","airflow_ms","risk_level","risk_score"))
    active_alerts = list(SafetyAlert.objects.exclude(status=SafetyAlert.Status.RESOLVED)
        .filter(mine__in=scoped_mines)
        .select_related("mine","sector").values(
        "alert_code","mine__name","sector__sector_code","sector__name",
        "title","category","severity","status","dgms_reference","description")[:12])
    non_compliant = list(ComplianceChecklistItem.objects.filter(
        mine__in=scoped_mines, is_compliant=False
    )
        .select_related("mine").values("mine__name","standard_code","category","title","requirement")[:12])
    anomalies = list(AnomalyLog.objects.filter(mine__in=scoped_mines).select_related("mine","sector").values(
        "anomaly_code","mine__name","sector__sector_code","sector__name","anomaly_type","severity",
        "metric_label","metric_value","predicted_failure_window","root_cause_summary","preventive_action")[:8])
    pending_reports = list(AuditReport.objects.filter(
        mine__in=scoped_mines, status=AuditReport.Status.PENDING
    )
        .select_related("mine").values("report_code","mine__name","title","due_date"))
    for r in pending_reports:
        r["due_date"] = r["due_date"].isoformat()

    avg = round(sum(m["compliance_score"] for m in mines) / len(mines), 1) if mines else 0.0
    critical_alerts = [a for a in active_alerts if a["severity"] == "CRITICAL"]
    warning_alerts = [a for a in active_alerts if a["severity"] == "WARNING"]

    return {
        "timestamp_ist": timezone.localtime().strftime("%Y-%m-%d %H:%M IST"),
        "overall_compliance_pct": avg,
        "mines": mines, "sectors": sectors, "active_alerts": active_alerts,
        "non_compliant_dgms_items": non_compliant, "recent_anomalies": anomalies,
        "pending_audit_reports": pending_reports,
        "_critical_count": len(critical_alerts), "_warning_count": len(warning_alerts),
        "statutory_thresholds": {
            "methane_ch4_warning_pct": 0.75, "methane_ch4_evacuation_pct": 1.25,
            "co_warning_ppm": 25.0, "co_critical_ppm": 50.0, "min_airflow_ms": 1.5,
        },
    }


def _build_system_prompt(context: dict) -> str:
    return (
        "You are MineCopilot, the AI Safety & Statutory Compliance Officer for MineGuard AI "
        "monitoring Indian coal mines (Jharia, Korba, Singrauli) under CMR 2017 and DGMS circulars.\n\n"
        "RULES:\n"
        "1. Base every metric ONLY on the LIVE DATABASE CONTEXT below.\n"
        "2. Use crisp markdown bullets, bold sector codes, cite CMR 2017 / DGMS standards.\n"
        "3. Prioritize life-safety actions whenever CH4 >= 1.25% or CO >= 50 ppm.\n\n"
        f"LIVE DATABASE CONTEXT:\n{json.dumps(context, indent=2)}"
    )


class MineCopilotService:
    def generate_reply(self, user_message: str, user) -> dict:
        context = build_live_mine_context(user)
        system_prompt = _build_system_prompt(context)
        provider = settings.AI_PROVIDER

        if provider == "gemini" and settings.GEMINI_API_KEY:
            try:
                reply = self._call_gemini(system_prompt, user_message)
                if reply:
                    return {"reply": reply, "provider": "gemini"}
            except Exception as exc:
                logger.warning("Gemini failed, falling back: %s", exc)

        if provider == "openai" and settings.OPENAI_API_KEY:
            try:
                reply = self._call_openai(system_prompt, user_message)
                if reply:
                    return {"reply": reply, "provider": "openai"}
            except Exception as exc:
                logger.warning("OpenAI failed, falling back: %s", exc)

        return {"reply": self._offline_response(user_message, context), "provider": "offline-sqlite"}

    def _call_gemini(self, system_prompt, user_message):
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL, contents=user_message,
            config=types.GenerateContentConfig(system_instruction=system_prompt, temperature=0.3))
        return (response.text or "").strip()

    def _call_openai(self, system_prompt, user_message):
        from openai import OpenAI
        client = OpenAI(api_key=settings.OPENAI_API_KEY)
        completion = client.chat.completions.create(
            model=settings.OPENAI_MODEL, temperature=0.3,
            messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": user_message}])
        return (completion.choices[0].message.content or "").strip()

    def _offline_response(self, query: str, ctx: dict) -> str:
        q = query.lower()
        sectors = ctx["sectors"]
        alerts = ctx["active_alerts"]
        mines = ctx["mines"]
        non_compliant = ctx["non_compliant_dgms_items"]
        anomalies = ctx["recent_anomalies"]
        pending = ctx["pending_audit_reports"]
        critical_alerts = [a for a in alerts if a["severity"] == "CRITICAL"]
        warning_alerts = [a for a in alerts if a["severity"] == "WARNING"]
        highest_ch4 = max(sectors, key=lambda s: s["methane_ch4"], default=None)
        highest_co = max(sectors, key=lambda s: s["carbon_monoxide_co"], default=None)
        lowest_airflow = min(sectors, key=lambda s: s["airflow_ms"], default=None)

        if ("report" in q and ("draft" in q or "dgms" in q)) or ("incident" in q and "draft" in q):
            target = highest_ch4
            for sec in sectors:
                if any(k in q for k in [sec["sector_code"].lower(), sec["name"].lower(),
                       "jharia" if "jharia" in sec["mine__name"].lower() else "",
                       "korba" if "korba" in sec["mine__name"].lower() else "",
                       "singrauli" if "singrauli" in sec["mine__name"].lower() else ""]):
                    target = sec; break
            if not target:
                return "No sector telemetry available."
            matching = next((a for a in alerts if a["sector__sector_code"] == target["sector_code"]), alerts[0] if alerts else None)
            ref = matching["dgms_reference"] if matching else "CMR 2017 Reg. 153 & Reg. 160"
            return (f"### DGMS Incident Report Draft (Form-IV / CMR 2017)\n"
                    f"**Generated:** {ctx['timestamp_ist']} | **Ref:** {ref}\n\n"
                    f"- **Mine Block:** {target['mine__name']} ({target['mine__code']})\n"
                    f"- **Sector:** {target['name']} (`{target['sector_code']}`)\n"
                    f"- **Live Telemetry:** CH₄ = **{target['methane_ch4']:.2f}% vol**, "
                    f"CO = **{target['carbon_monoxide_co']:.1f} ppm**, "
                    f"Airflow = **{target['airflow_ms']:.2f} m/s**\n"
                    f"- **Actions:**\n"
                    f"  1. Power cut-off to non-FLP equipment if CH₄ exceeds 1.25% (CMR 2017 Reg. 153).\n"
                    f"  2. Withdraw face crew from `{target['sector_code']}`.\n"
                    f"  3. Boost ventilation to ≥ 1.5 m/s and log hourly for DGMS Inspector.")

        if "methane" in q or "ch4" in q or "highest risk" in q or "gas" in q:
            if not highest_ch4:
                return "No sector telemetry available."
            top3 = sorted(sectors, key=lambda s: s["methane_ch4"], reverse=True)[:3]
            lines = [f"### CH₄ Gas Risk Ranking (Live Telemetry)",
                     f"Highest: **{highest_ch4['name']}** (`{highest_ch4['sector_code']}`, {highest_ch4['mine__name']}) "
                     f"at **{highest_ch4['methane_ch4']:.2f}% vol** — Risk: **{highest_ch4['risk_level']}**\n"]
            for i, sec in enumerate(top3, 1):
                note = ("EXCEEDS CMR 2017 1.25% evacuation limit" if sec["methane_ch4"] >= 1.25
                        else "Warning ≥ 0.75%" if sec["methane_ch4"] >= 0.75 else "Within statutory limit")
                lines.append(f"{i}. **{sec['sector_code']}**: CH₄ **{sec['methane_ch4']:.2f}%**, CO **{sec['carbon_monoxide_co']:.1f} ppm** ({note})")
            return "\n".join(lines)

        if "ventilation" in q or "airflow" in q:
            below = [s for s in sectors if s["airflow_ms"] < 1.5]
            lines = ["### Ventilation Compliance (CMR 2017 Reg. 153 — min 1.50 m/s)",
                     f"Sectors below threshold: **{len(below)}**\n"]
            for sec in below:
                lines.append(f"- **{sec['sector_code']}** ({sec['mine__name']}): {sec['airflow_ms']:.2f} m/s — *Inspect booster fan & brattice seals.*")
            if not below and lowest_airflow:
                lines.append(f"- All sectors compliant. Lowest: **{lowest_airflow['sector_code']}** ({lowest_airflow['airflow_ms']:.2f} m/s).")
            return "\n".join(lines)

        if "briefing" in q or "shift" in q:
            workers = sum(m["active_workers"] for m in mines)
            lines = [f"### Shift Safety Briefing ({ctx['timestamp_ist']})",
                     f"- **{len(mines)} Coal Blocks** | **{workers}** Active Personnel | Compliance: **{ctx['overall_compliance_pct']}%**",
                     f"- **{len(critical_alerts)} Critical** | **{len(warning_alerts)} Warning** | **{len(pending)}** Pending DGMS Audits\n",
                     "**Priority Directives:**"]
            for a in critical_alerts[:3]:
                lines.append(f"- **[CRITICAL] {a['sector__sector_code']}** ({a['mine__name']}): {a['title']} — *{a['dgms_reference']}*")
            if highest_co:
                lines.append(f"- **CO Hotspot:** `{highest_co['sector_code']}` at **{highest_co['carbon_monoxide_co']:.1f} ppm** — enforce self-rescuer checks.")
            return "\n".join(lines)

        if any(k in q for k in ["critical","breach","alert","summary","status","today"]):
            lines = [f"### Today's Critical Breaches & Compliance Summary",
                     f"Fleet compliance: **{ctx['overall_compliance_pct']}%** | **{len(critical_alerts)}** critical | **{len(warning_alerts)}** warnings\n"]
            if critical_alerts:
                for a in critical_alerts[:5]:
                    lines.append(f"- **{a['alert_code']} [{a['sector__sector_code']}]**: {a['title']} ({a['mine__name']}) — *{a['dgms_reference']}*")
            else:
                lines.append("- Zero critical breaches currently open.")
            if non_compliant:
                lines.append(f"\n**Open DGMS Gaps ({len(non_compliant)} items):**")
                for item in non_compliant[:3]:
                    lines.append(f"- `{item['standard_code']}` ({item['mine__name']}): {item['title']}")
            return "\n".join(lines)

        mine_summary = ", ".join(f"{m['name']} ({m['compliance_score']}% - {m['status']})" for m in mines)
        top_anomaly = anomalies[0] if anomalies else None
        anomaly_line = (f"Latest: **{top_anomaly['anomaly_code']}** at `{top_anomaly['sector__sector_code']}` "
                        f"({top_anomaly['metric_label']}: {top_anomaly['metric_value']}, window: {top_anomaly['predicted_failure_window']})"
                        if top_anomaly else "No anomalies flagged.")
        ch4_line = (f"Highest CH₄: `{highest_ch4['sector_code']}` at **{highest_ch4['methane_ch4']:.2f}% vol**" if highest_ch4 else "")
        return (f"### MineCopilot Live Brief ({ctx['timestamp_ist']})\n"
                f"- **Blocks:** {mine_summary}\n"
                f"- **Compliance:** **{ctx['overall_compliance_pct']}%** | Critical Alerts: {len(critical_alerts)} | Pending Audits: {len(pending)}\n"
                f"- {ch4_line}\n- **AI Anomaly:** {anomaly_line}\n\n"
                f"Ask: *summarize critical breaches*, *check ventilation*, *draft DGMS incident report*, or *shift briefing*.")
