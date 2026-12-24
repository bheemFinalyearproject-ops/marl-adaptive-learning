"""Relational database schema for the AI-Based Personalized Learning System (MARL).

Designed for seamless portability between SQLite (local dev) and MySQL 8 (production).
Maps directly to all 7 system architecture blocks and 6 functional modules.
"""
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    ROLE_STUDENT = "student"
    ROLE_TUTOR = "tutor"
    ROLE_ADMIN = "admin"
    ROLE_CHOICES = [
        (ROLE_STUDENT, "Student"),
        (ROLE_TUTOR, "Tutor"),
        (ROLE_ADMIN, "Administrator"),
    ]

    STYLE_VISUAL = "visual"
    STYLE_PRACTICE = "practice"
    STYLE_COLLABORATIVE = "collaborative"
    STYLE_THEORETICAL = "theoretical"
    STYLE_CHOICES = [
        (STYLE_VISUAL, "Visual & Worked Examples"),
        (STYLE_PRACTICE, "Hands-on Practice"),
        (STYLE_COLLABORATIVE, "Peer Collaborative"),
        (STYLE_THEORETICAL, "Conceptual & Theoretical"),
    ]

    role = models.CharField(max_length=16, choices=ROLE_CHOICES, default=ROLE_STUDENT, db_index=True)
    department = models.CharField(max_length=100, default="Computer Science & AI")
    semester = models.CharField(max_length=40, default="Semester 6")
    learning_style = models.CharField(max_length=20, choices=STYLE_CHOICES, default=STYLE_PRACTICE)
    target_mastery = models.PositiveSmallIntegerField(default=85)
    xp_points = models.PositiveIntegerField(default=0)
    streak_days = models.PositiveSmallIntegerField(default=1)
    avatar_color = models.CharField(max_length=16, default="#0F766E")
    bio = models.CharField(max_length=280, blank=True, default="")
    last_active_date = models.DateField(default=timezone.now)

    @property
    def full_name(self):
        name = f"{self.first_name} {self.last_name}".strip()
        return name or self.username

    @property
    def initials(self):
        parts = self.full_name.split()
        if len(parts) >= 2:
            return (parts[0][0] + parts[-1][0]).upper()
        return self.username[:2].upper()

    @property
    def level(self):
        return max(1, (self.xp_points // 250) + 1)

    class Meta:
        db_table = "marl_users"


class Subject(models.Model):
    code = models.CharField(max_length=16, unique=True)
    title = models.CharField(max_length=120)
    description = models.TextField()
    accent_color = models.CharField(max_length=16, default="#0F766E")
    order = models.PositiveSmallIntegerField(default=1)

    class Meta:
        db_table = "marl_subjects"
        ordering = ["order", "code"]

    def __str__(self):
        return f"{self.code} — {self.title}"


class LearningModule(models.Model):
    DIFF_EASY = "easy"
    DIFF_MEDIUM = "medium"
    DIFF_HARD = "hard"
    DIFF_CHOICES = [
        (DIFF_EASY, "Foundation"),
        (DIFF_MEDIUM, "Applied"),
        (DIFF_HARD, "Challenge"),
    ]

    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="modules")
    title = models.CharField(max_length=150)
    difficulty = models.CharField(max_length=12, choices=DIFF_CHOICES, default=DIFF_MEDIUM, db_index=True)
    duration_minutes = models.PositiveSmallIntegerField(default=15)
    summary = models.TextField()
    key_concepts = models.JSONField(default=list)
    worked_example = models.TextField(blank=True, default="")
    order = models.PositiveSmallIntegerField(default=1)

    class Meta:
        db_table = "marl_learning_modules"
        ordering = ["subject", "order"]

    def __str__(self):
        return f"[{self.subject.code}] {self.title} ({self.difficulty})"


class QuizQuestion(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="questions")
    module = models.ForeignKey(LearningModule, on_delete=models.CASCADE, related_name="questions")
    difficulty = models.CharField(max_length=12, choices=LearningModule.DIFF_CHOICES, default=LearningModule.DIFF_MEDIUM, db_index=True)
    prompt = models.TextField()
    options = models.JSONField(default=list)
    correct_index = models.PositiveSmallIntegerField(default=0)
    explanation = models.TextField()
    hint_text = models.CharField(max_length=255, blank=True, default="")
    points = models.PositiveSmallIntegerField(default=20)

    class Meta:
        db_table = "marl_quiz_questions"


class StudentMastery(models.Model):
    TREND_RISING = "rising"
    TREND_STEADY = "steady"
    TREND_DROPPING = "dropping"
    TREND_CHOICES = [
        (TREND_RISING, "Rising"),
        (TREND_STEADY, "Steady"),
        (TREND_DROPPING, "Needs Support"),
    ]

    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="mastery_records")
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="mastery_records")
    mastery_score = models.FloatField(default=42.0)        # 0–100
    engagement_score = models.FloatField(default=68.0)     # 0–100
    accuracy_rate = models.FloatField(default=50.0)        # 0–100
    avg_response_seconds = models.FloatField(default=24.0)
    collaboration_score = models.FloatField(default=55.0)  # 0–100
    attempts_count = models.PositiveIntegerField(default=0)
    correct_count = models.PositiveIntegerField(default=0)
    streak_count = models.PositiveSmallIntegerField(default=0)
    hints_used = models.PositiveIntegerField(default=0)
    trend = models.CharField(max_length=12, choices=TREND_CHOICES, default=TREND_STEADY)
    last_updated = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "marl_student_mastery"
        unique_together = ("student", "subject")


class InteractionLog(models.Model):
    """Block 1 & 2: Raw interaction events + normalized feature vector."""
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="interactions")
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="interactions")
    module = models.ForeignKey(LearningModule, on_delete=models.SET_NULL, null=True, blank=True)
    question = models.ForeignKey(QuizQuestion, on_delete=models.SET_NULL, null=True, blank=True)
    interaction_type = models.CharField(max_length=32, default="quiz_answer", db_index=True)
    difficulty = models.CharField(max_length=12, default="medium")
    selected_index = models.SmallIntegerField(null=True, blank=True)
    is_correct = models.BooleanField(default=False)
    response_time_seconds = models.FloatField(default=20.0)
    used_hint = models.BooleanField(default=False)
    normalized_features = models.JSONField(default=dict)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = "marl_interaction_logs"
        ordering = ["-created_at"]


class MARLQTable(models.Model):
    """Block 4: Persistent Multi-Agent Q-Learning table."""
    state_key = models.CharField(max_length=100, db_index=True)
    action = models.CharField(max_length=40, db_index=True)
    agent_role = models.CharField(max_length=24, default="tutor")
    q_value = models.FloatField(default=0.0)
    visit_count = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "marl_q_table"
        unique_together = ("state_key", "action", "agent_role")


class RLTransition(models.Model):
    """Block 4 & 5: Full (S, A, R, S', Q_before, Q_after, Q_tot) transition ledger."""
    student = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="rl_transitions")
    subject = models.ForeignKey(Subject, on_delete=models.SET_NULL, null=True, blank=True)
    episode_number = models.PositiveIntegerField(default=1, db_index=True)
    state_key = models.CharField(max_length=100)
    action = models.CharField(max_length=40)
    reward = models.FloatField(default=0.0)
    reward_breakdown = models.JSONField(default=dict)
    next_state_key = models.CharField(max_length=100)
    q_before = models.FloatField(default=0.0)
    q_after = models.FloatField(default=0.0)
    td_error = models.FloatField(default=0.0)
    epsilon = models.FloatField(default=0.18)
    q_total_mix = models.FloatField(default=0.0)  # QMIX-inspired cooperative value
    algorithm = models.CharField(max_length=24, default="QMIX-MARL")
    is_simulation = models.BooleanField(default=False, db_index=True)
    rationale = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = "marl_rl_transitions"
        ordering = ["-created_at"]


class EvaluationRecord(models.Model):
    """Block 5: Evaluator Agent scores, feedback & adaptive recommendations."""
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="evaluations")
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="evaluations")
    module = models.ForeignKey(LearningModule, on_delete=models.SET_NULL, null=True, blank=True)
    score_pct = models.FloatField(default=0.0)
    reward_earned = models.FloatField(default=0.0)
    feedback_text = models.TextField()
    strengths = models.CharField(max_length=240, blank=True, default="")
    weak_areas = models.CharField(max_length=240, blank=True, default="")
    recommended_action = models.CharField(max_length=40, default="assign_medium_practice")
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = "marl_evaluation_records"
        ordering = ["-created_at"]


class CollaborationPod(models.Model):
    """Block 3: Coordinator-assigned peer learning pod."""
    name = models.CharField(max_length=120)
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="pods")
    topic_focus = models.CharField(max_length=180)
    coordinator_note = models.TextField(blank=True, default="")
    synergy_score = models.FloatField(default=74.0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "marl_collaboration_pods"


class PodMembership(models.Model):
    pod = models.ForeignKey(CollaborationPod, on_delete=models.CASCADE, related_name="memberships")
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="pod_memberships")
    pod_role = models.CharField(max_length=24, default="peer")  # mentor | peer | explorer
    contributions = models.PositiveIntegerField(default=0)
    joined_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "marl_pod_memberships"
        unique_together = ("pod", "student")


class PodMessage(models.Model):
    """Real peer & tutor chat inside a collaborative learning pod."""
    pod = models.ForeignKey(CollaborationPod, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    sender_label = models.CharField(max_length=80)
    is_agent_tip = models.BooleanField(default=False)
    content = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "marl_pod_messages"
        ordering = ["created_at"]


class AgentMessage(models.Model):
    """Block 3: Live multi-agent communication bus (Student/Tutor/Evaluator/Coordinator)."""
    AGENT_CHOICES = [
        ("student", "Student Agent"),
        ("tutor", "Tutor Agent"),
        ("evaluator", "Evaluator Agent"),
        ("coordinator", "Coordinator Agent"),
    ]
    student = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="agent_messages")
    subject = models.ForeignKey(Subject, on_delete=models.SET_NULL, null=True, blank=True)
    source_agent = models.CharField(max_length=16, choices=AGENT_CHOICES)
    target_agent = models.CharField(max_length=16, choices=AGENT_CHOICES)
    message_type = models.CharField(max_length=32, default="policy_update")
    payload_summary = models.TextField()
    metric_value = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = "marl_agent_messages"
        ordering = ["-created_at"]


class SystemConfig(models.Model):
    """Admin-controlled MARL hyperparameters & classroom policy settings."""
    key = models.CharField(max_length=32, unique=True, default="global")
    active_algorithm = models.CharField(max_length=24, default="QMIX-MARL")
    learning_rate_alpha = models.FloatField(default=0.25)
    discount_factor_gamma = models.FloatField(default=0.90)
    exploration_epsilon = models.FloatField(default=0.18)
    epsilon_min = models.FloatField(default=0.05)
    epsilon_decay = models.FloatField(default=0.992)
    collab_bonus = models.FloatField(default=0.80)
    fairness_weight = models.FloatField(default=0.35)
    current_episode = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "marl_system_config"

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(key="global")
        return obj
