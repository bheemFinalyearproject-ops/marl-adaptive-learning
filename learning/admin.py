from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import (
    AgentMessage,
    CollaborationPod,
    EvaluationRecord,
    InteractionLog,
    LearningModule,
    MARLQTable,
    PodMembership,
    PodMessage,
    QuizQuestion,
    RLTransition,
    StudentMastery,
    Subject,
    SystemConfig,
    User,
)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "role", "department", "xp_points", "streak_days", "is_active")
    list_filter = ("role", "department", "is_active")
    fieldsets = BaseUserAdmin.fieldsets + (
        ("MARL Profile", {"fields": ("role", "department", "semester", "learning_style", "target_mastery", "xp_points", "streak_days")}),
    )


admin.site.register(Subject)
admin.site.register(LearningModule)
admin.site.register(QuizQuestion)
admin.site.register(StudentMastery)
admin.site.register(InteractionLog)
admin.site.register(MARLQTable)
admin.site.register(RLTransition)
admin.site.register(EvaluationRecord)
admin.site.register(CollaborationPod)
admin.site.register(PodMembership)
admin.site.register(PodMessage)
admin.site.register(AgentMessage)
admin.site.register(SystemConfig)
