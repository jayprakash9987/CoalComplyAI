from django.contrib import admin
from .models import (AnomalyLog, AuditReport, ComplianceChecklistItem, ComplianceTrend,
                     AccountAuditLog, CopilotChatLog, MineBlock, MineSector,
                     SafetyAlert, TelemetryReading, UserProfile)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "status", "role", "requested_role", "assigned_mine", "email_verified")
    list_filter = ("status", "role", "email_verified")
    search_fields = ("user__email", "user__first_name", "user__last_name", "organization")
    readonly_fields = tuple(field.name for field in UserProfile._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AccountAuditLog)
class AccountAuditLogAdmin(admin.ModelAdmin):
    list_display = ("event", "actor", "subject", "ip_address", "created_at")
    list_filter = ("event", "created_at")
    search_fields = ("actor__email", "subject__email")
    readonly_fields = ("actor", "subject", "event", "ip_address", "details", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


admin.site.register(MineBlock)
admin.site.register(MineSector)
admin.site.register(TelemetryReading)
admin.site.register(SafetyAlert)
admin.site.register(ComplianceChecklistItem)
admin.site.register(AnomalyLog)
admin.site.register(ComplianceTrend)
admin.site.register(AuditReport)
admin.site.register(CopilotChatLog)
