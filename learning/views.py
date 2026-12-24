"""Views and REST JSON APIs for the MARL Adaptive Learning Platform."""
import csv
import json
from collections import defaultdict

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db import connection
from django.db.models import Avg, Count, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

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
from .services.marl_engine import (
    ACTION_META,
    TUTOR_ACTIONS,
    get_q_row,
    process_collaboration_contribution,
    process_quiz_answer,
    recommend_action,
    run_marl_simulation,
)
from .services.preprocessing import encode_state


def _parse_json(request):
    try:
        return json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return {}


def _ensure_student_mastery(user: User):
    for subj in Subject.objects.all():
        StudentMastery.objects.get_or_create(
            student=user,
            subject=subj,
            defaults={
                "mastery_score": 45.0,
                "engagement_score": 70.0,
                "accuracy_rate": 50.0,
                "collaboration_score": 55.0,
                "trend": StudentMastery.TREND_STEADY,
            },
        )


def _compute_badges(user: User, masteries, total_evals: int, pod_contribs: int):
    avg_m = sum(m.mastery_score for m in masteries) / len(masteries) if masteries else 0
    return [
        {
            "title": "Consistent Learner",
            "detail": f"{user.streak_days}-day active streak",
            "earned": user.streak_days >= 5,
            "tone": "teal",
        },
        {
            "title": "Mastery Builder",
            "detail": "Reach 70%+ in any subject",
            "earned": any(m.mastery_score >= 70 for m in masteries),
            "tone": "amber",
        },
        {
            "title": "Peer Mentor",
            "detail": "3+ collaborative pod insights",
            "earned": pod_contribs >= 3,
            "tone": "green",
        },
        {
            "title": "RL Explorer",
            "detail": "Complete 6+ evaluated sessions",
            "earned": total_evals >= 6,
            "tone": "sky",
        },
        {
            "title": "Honor Cohort",
            "detail": "80%+ overall mastery average",
            "earned": avg_m >= 80,
            "tone": "slate",
        },
    ]


# ---------------------------------------------------------------------------
# Health & Auth Pages
# ---------------------------------------------------------------------------

@require_GET
def health_check(request):
    db_ok = True
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
    except Exception:
        db_ok = False
    return JsonResponse({
        "status": "ok" if db_ok else "degraded",
        "database": connection.vendor,
        "db_connected": db_ok,
        "timestamp": timezone.now().isoformat(),
    }, status=200 if db_ok else 503)


def auth_login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    error = None
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user is not None:
            if not user.is_active:
                error = "This account is deactivated. Contact an administrator."
            else:
                login(request, user)
                return redirect("dashboard")
        else:
            error = "Invalid username or password. You can also try a demo role below."
    return render(request, "auth.html", {"mode": "login", "error": error})


def auth_register_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    error = None
    if request.method == "POST":
        username = request.POST.get("username", "").strip().lower()
        email = request.POST.get("email", "").strip()
        full_name = request.POST.get("full_name", "").strip()
        password = request.POST.get("password", "")
        role = request.POST.get("role", User.ROLE_STUDENT)
        learning_style = request.POST.get("learning_style", User.STYLE_PRACTICE)
        if role not in (User.ROLE_STUDENT, User.ROLE_TUTOR):
            role = User.ROLE_STUDENT

        if not username or len(username) < 3:
            error = "Username must be at least 3 characters."
        elif len(password) < 6:
            error = "Password must be at least 6 characters."
        elif User.objects.filter(username=username).exists():
            error = "That username is already taken."
        else:
            parts = full_name.split(" ", 1)
            user = User.objects.create_user(
                username=username,
                email=email or f"{username}@marl.edu",
                password=password,
                first_name=parts[0] if parts else username,
                last_name=parts[1] if len(parts) > 1 else "",
                role=role,
                learning_style=learning_style,
                avatar_color="#0F766E" if role == "student" else "#0369A1",
            )
            _ensure_student_mastery(user)
            login(request, user)
            return redirect("dashboard")

    return render(request, "auth.html", {"mode": "register", "error": error})


def auth_logout_view(request):
    logout(request)
    return redirect("login")


@login_required
def dashboard_page(request):
    user = request.user
    _ensure_student_mastery(user)
    return render(request, "dashboard.html", {
        "user_json": json.dumps({
            "id": user.id,
            "username": user.username,
            "full_name": user.full_name,
            "initials": user.initials,
            "email": user.email,
            "role": user.role,
            "department": user.department,
            "semester": user.semester,
            "learning_style": user.learning_style,
            "target_mastery": user.target_mastery,
            "xp_points": user.xp_points,
            "level": user.level,
            "streak_days": user.streak_days,
            "avatar_color": user.avatar_color,
            "bio": user.bio,
        }),
        "db_engine": connection.vendor.upper(),
    })


# ---------------------------------------------------------------------------
# Student Overview Dashboard API
# ---------------------------------------------------------------------------

@login_required
@require_GET
def api_dashboard(request):
    user = request.user
    _ensure_student_mastery(user)
    config = SystemConfig.get_solo()

    masteries = list(StudentMastery.objects.filter(student=user).select_related("subject").order_by("subject__order"))
    overall_mastery = round(sum(m.mastery_score for m in masteries) / len(masteries), 1) if masteries else 0.0
    avg_engagement = round(sum(m.engagement_score for m in masteries) / len(masteries), 1) if masteries else 0.0
    avg_accuracy = round(sum(m.accuracy_rate for m in masteries) / len(masteries), 1) if masteries else 0.0
    avg_collab = round(sum(m.collaboration_score for m in masteries) / len(masteries), 1) if masteries else 0.0

    # Cumulative RL reward for this user (or system-wide fallback for tutors/admins)
    reward_qs = EvaluationRecord.objects.filter(student=user)
    total_reward = round(reward_qs.aggregate(s=Sum("reward_earned"))["s"] or 0.0, 2)
    eval_count = reward_qs.count()

    # Build subject breakdown & pick priority weak/active subject for primary recommendation
    subject_cards = []
    recs = []
    for m in masteries:
        rec = recommend_action(m, explore=False)
        recs.append((m, rec))
        subject_cards.append({
            "subject_id": m.subject.id,
            "code": m.subject.code,
            "title": m.subject.title,
            "accent_color": m.subject.accent_color,
            "mastery_score": round(m.mastery_score, 1),
            "engagement_score": round(m.engagement_score, 1),
            "accuracy_rate": round(m.accuracy_rate, 1),
            "avg_response_seconds": round(m.avg_response_seconds, 1),
            "collaboration_score": round(m.collaboration_score, 1),
            "attempts_count": m.attempts_count,
            "streak_count": m.streak_count,
            "trend": m.trend,
            "state_key": rec["state_key"],
            "recommended_action": rec["action_short"],
            "recommended_difficulty": rec["difficulty"],
            "features": rec["features"],
        })

    # Prioritize lowest mastery subject needing attention for top recommendation
    priority_m, primary_rec = min(recs, key=lambda pair: pair[0].mastery_score + (10 if pair[0].trend == "rising" else 0))

    # Timeline for SVG Mastery & Reward chart
    recent_evals = list(reward_qs.select_related("subject", "module").order_by("-created_at")[:10])[::-1]
    timeline = [
        {
            "label": e.created_at.strftime("%b %d"),
            "score": round(e.score_pct, 1),
            "reward": round(e.reward_earned, 2),
            "subject": e.subject.code,
            "module": e.module.title if e.module else e.subject.title,
        }
        for e in recent_evals
    ]

    # Live multi-agent messages (prioritize user's messages + global updates)
    agent_msgs = list(AgentMessage.objects.select_related("subject").order_by("-created_at")[:12])
    agent_feed = [
        {
            "id": msg.id,
            "source_agent": msg.source_agent,
            "target_agent": msg.target_agent,
            "message_type": msg.message_type,
            "subject": msg.subject.code if msg.subject else "ALL",
            "summary": msg.payload_summary,
            "metric_value": round(msg.metric_value, 2) if msg.metric_value is not None else None,
            "time": msg.created_at.strftime("%H:%M"),
        }
        for msg in agent_msgs
    ]

    # Collaboration pod summary
    user_pods = CollaborationPod.objects.filter(memberships__student=user).select_related("subject")
    if not user_pods.exists():
        user_pods = CollaborationPod.objects.all()[:2]
    pod_synergy = round(user_pods.aggregate(a=Avg("synergy_score"))["a"] or 0.0, 1)
    pod_contribs = PodMembership.objects.filter(student=user).aggregate(s=Sum("contributions"))["s"] or 0

    return JsonResponse({
        "user": {
            "id": user.id,
            "username": user.username,
            "full_name": user.full_name,
            "first_name": user.first_name or user.username,
            "initials": user.initials,
            "role": user.role,
            "xp_points": user.xp_points,
            "level": user.level,
            "streak_days": user.streak_days,
            "target_mastery": user.target_mastery,
            "learning_style": user.learning_style,
        },
        "kpis": {
            "overall_mastery": overall_mastery,
            "avg_engagement": avg_engagement,
            "avg_accuracy": avg_accuracy,
            "avg_collaboration": avg_collab,
            "total_reward": total_reward,
            "evaluations_completed": eval_count,
            "pod_synergy": pod_synergy,
            "episode_number": config.current_episode,
        },
        "policy": {
            "algorithm": config.active_algorithm,
            "alpha": config.learning_rate_alpha,
            "gamma": config.discount_factor_gamma,
            "epsilon": round(config.exploration_epsilon, 3),
            "episode": config.current_episode,
        },
        "primary_recommendation": {
            **primary_rec,
            "subject_code": priority_m.subject.code,
            "subject_title": priority_m.subject.title,
            "current_mastery": round(priority_m.mastery_score, 1),
        },
        "subjects": subject_cards,
        "timeline": timeline,
        "agent_feed": agent_feed,
        "badges": _compute_badges(user, masteries, eval_count, pod_contribs),
        "recent_evaluations": [
            {
                "id": e.id,
                "subject": e.subject.code,
                "module": e.module.title if e.module else e.subject.title,
                "score_pct": round(e.score_pct, 1),
                "reward": round(e.reward_earned, 2),
                "feedback": e.feedback_text,
                "date": e.created_at.strftime("%b %d, %H:%M"),
            }
            for e in list(recent_evals)[::-1][:5]
        ],
    })


# ---------------------------------------------------------------------------
# Adaptive Learning & Quiz Engine API
# ---------------------------------------------------------------------------

@login_required
@require_GET
def api_subjects(request):
    user = request.user
    _ensure_student_mastery(user)
    mastery_map = {
        m.subject_id: m for m in StudentMastery.objects.filter(student=user)
    }
    subjects_out = []
    for subj in Subject.objects.prefetch_related("modules__questions").all():
        m = mastery_map.get(subj.id)
        rec = recommend_action(m) if m else None
        subjects_out.append({
            "id": subj.id,
            "code": subj.code,
            "title": subj.title,
            "description": subj.description,
            "accent_color": subj.accent_color,
            "mastery_score": round(m.mastery_score, 1) if m else 45.0,
            "trend": m.trend if m else "steady",
            "recommended_action": rec["action_label"] if rec else "Applied Practice",
            "recommended_difficulty": rec["difficulty"] if rec else "medium",
            "modules": [
                {
                    "id": mod.id,
                    "title": mod.title,
                    "difficulty": mod.difficulty,
                    "duration_minutes": mod.duration_minutes,
                    "summary": mod.summary,
                    "key_concepts": mod.key_concepts,
                    "worked_example": mod.worked_example,
                    "question_count": mod.questions.count(),
                }
                for mod in subj.modules.all()
            ],
        })
    return JsonResponse({"subjects": subjects_out})


@login_required
@require_GET
def api_next_quiz(request):
    subject_code = request.GET.get("subject", "").strip().upper()
    difficulty = request.GET.get("difficulty", "").strip().lower()
    module_id = request.GET.get("module_id")
    exclude_raw = request.GET.get("exclude", "")
    exclude_ids = [int(x) for x in exclude_raw.split(",") if x.isdigit()]

    qs = QuizQuestion.objects.select_related("subject", "module")
    if module_id and module_id.isdigit():
        qs = qs.filter(module_id=int(module_id))
    else:
        if subject_code:
            qs = qs.filter(subject__code=subject_code)
        if difficulty in ("easy", "medium", "hard"):
            qs = qs.filter(difficulty=difficulty)

    filtered = qs.exclude(id__in=exclude_ids)
    q = filtered.order_by("?").first() or qs.order_by("?").first()
    if not q:
        q = QuizQuestion.objects.select_related("subject", "module").order_by("?").first()
    if not q:
        return JsonResponse({"error": "No quiz questions available."}, status=404)

    return JsonResponse({
        "question": {
            "id": q.id,
            "subject_code": q.subject.code,
            "subject_title": q.subject.title,
            "module_id": q.module.id,
            "module_title": q.module.title,
            "difficulty": q.difficulty,
            "points": q.points,
            "prompt": q.prompt,
            "options": q.options,
            "hint_text": q.hint_text,
            "worked_example": q.module.worked_example,
        }
    })


@login_required
@require_POST
def api_submit_quiz(request):
    data = _parse_json(request)
    question_id = data.get("question_id")
    selected_index = data.get("selected_index")
    response_time = data.get("response_time_seconds", 18.0)
    used_hint = bool(data.get("used_hint", False))

    if question_id is None or selected_index is None:
        return JsonResponse({"error": "question_id and selected_index are required."}, status=400)

    question = QuizQuestion.objects.select_related("subject", "module").filter(id=question_id).first()
    if not question:
        return JsonResponse({"error": "Question not found."}, status=404)

    result = process_quiz_answer(
        student=request.user,
        question=question,
        selected_index=int(selected_index),
        response_time_seconds=float(response_time),
        used_hint=used_hint,
    )
    return JsonResponse(result)


# ---------------------------------------------------------------------------
# Multi-Agent Collaboration Pods API
# ---------------------------------------------------------------------------

@login_required
@require_GET
def api_pods(request):
    user = request.user
    pods = CollaborationPod.objects.select_related("subject").prefetch_related("memberships__student", "messages").all()
    out = []
    for pod in pods:
        members = [
            {
                "id": m.student.id,
                "name": m.student.full_name,
                "initials": m.student.initials,
                "color": m.student.avatar_color,
                "pod_role": m.pod_role,
                "contributions": m.contributions,
                "is_me": m.student_id == user.id,
            }
            for m in pod.memberships.all()
        ]
        msgs = [
            {
                "id": msg.id,
                "sender_label": msg.sender_label,
                "is_agent_tip": msg.is_agent_tip,
                "content": msg.content,
                "created_at": msg.created_at.strftime("%H:%M"),
            }
            for msg in pod.messages.all()
        ]
        out.append({
            "id": pod.id,
            "name": pod.name,
            "subject_code": pod.subject.code,
            "subject_title": pod.subject.title,
            "topic_focus": pod.topic_focus,
            "coordinator_note": pod.coordinator_note,
            "synergy_score": round(pod.synergy_score, 1),
            "members": members,
            "messages": msgs[-20:],
            "is_member": any(mb["is_me"] for mb in members),
        })
    return JsonResponse({"pods": out})


@login_required
@require_POST
def api_pod_message(request, pod_id):
    pod = CollaborationPod.objects.select_related("subject").filter(id=pod_id).first()
    if not pod:
        return JsonResponse({"error": "Pod not found."}, status=404)
    data = _parse_json(request)
    content = (data.get("content") or "").strip()
    if not content:
        return JsonResponse({"error": "Message cannot be empty."}, status=400)
    res = process_collaboration_contribution(request.user, pod, content)
    return JsonResponse(res)


@login_required
@require_POST
def api_pods_rebalance(request):
    """Coordinator Agent evaluates classroom variance and suggests optimal pod pairing."""
    subjects = list(Subject.objects.all())
    if not subjects:
        return JsonResponse({"error": "No subjects available."}, status=400)

    # Identify subject with lowest average mastery across students
    worst_subj = None
    worst_avg = 999.0
    for s in subjects:
        avg_m = StudentMastery.objects.filter(subject=s, student__role="student").aggregate(a=Avg("mastery_score"))["a"]
        if avg_m is not None and avg_m < worst_avg:
            worst_avg = avg_m
            worst_subj = s
    worst_subj = worst_subj or subjects[0]

    masteries = list(
        StudentMastery.objects.filter(subject=worst_subj, student__role="student")
        .select_related("student")
        .order_by("-mastery_score")
    )
    if len(masteries) >= 2:
        mentor = masteries[0].student
        explorer = masteries[-1].student
        note = (
            f"Coordinator rebalanced for fairness on {worst_subj.code} (avg {worst_avg:.1f}%): "
            f"paired {mentor.full_name} ({masteries[0].mastery_score:.0f}%) with "
            f"{explorer.full_name} ({masteries[-1].mastery_score:.0f}%)."
        )
        pod, _ = CollaborationPod.objects.get_or_create(
            subject=worst_subj,
            defaults={
                "name": f"Pod Focus · {worst_subj.code} Mastery",
                "topic_focus": f"Targeted {worst_subj.title} Reinforcement",
                "coordinator_note": note,
                "synergy_score": 76.0,
            },
        )
        pod.coordinator_note = note
        pod.save(update_fields=["coordinator_note"])
        PodMembership.objects.update_or_create(pod=pod, student=mentor, defaults={"pod_role": "mentor"})
        PodMembership.objects.update_or_create(pod=pod, student=explorer, defaults={"pod_role": "explorer"})
        AgentMessage.objects.create(
            subject=worst_subj,
            source_agent="coordinator",
            target_agent="student",
            message_type="pod_rebalance",
            payload_summary=note,
            metric_value=worst_avg,
        )
        return JsonResponse({"status": "rebalanced", "note": note, "pod_name": pod.name})

    return JsonResponse({"status": "unchanged", "note": "Need at least 2 students to rebalance pods."})


# ---------------------------------------------------------------------------
# MARL Agent Lab API
# ---------------------------------------------------------------------------

@login_required
@require_GET
def api_marl_lab(request):
    config = SystemConfig.get_solo()
    q_rows = list(MARLQTable.objects.all().order_by("-updated_at")[:120])

    # Pivot Q-table by state_key -> {action: q_value}
    grouped = defaultdict(dict)
    visits = defaultdict(int)
    for r in q_rows:
        grouped[r.state_key][r.action] = round(r.q_value, 3)
        visits[r.state_key] += r.visit_count

    q_matrix = [
        {
            "state_key": sk,
            "visits": visits[sk],
            "actions": {a: grouped[sk].get(a, 0.0) for a in TUTOR_ACTIONS},
            "best_action": max(TUTOR_ACTIONS, key=lambda a: grouped[sk].get(a, 0.0)),
        }
        for sk in list(grouped.keys())[:10]
    ]

    transitions = list(RLTransition.objects.select_related("subject", "student").order_by("-id")[:32])
    curve = [
        {
            "episode": t.episode_number,
            "reward": round(t.reward, 2),
            "td_error": round(abs(t.td_error), 3),
            "q_total_mix": round(t.q_total_mix, 3),
            "is_sim": t.is_simulation,
        }
        for t in reversed(transitions)
    ]

    recent_ledger = [
        {
            "id": t.id,
            "episode": t.episode_number,
            "state_key": t.state_key,
            "action": ACTION_META.get(t.action, {}).get("short", t.action),
            "reward": round(t.reward, 2),
            "next_state_key": t.next_state_key,
            "q_before": round(t.q_before, 3),
            "q_after": round(t.q_after, 3),
            "td_error": round(t.td_error, 3),
            "q_total_mix": round(t.q_total_mix, 3),
            "is_simulation": t.is_simulation,
            "source": "Simulation" if t.is_simulation else (t.student.username if t.student else "Live"),
            "rationale": t.rationale,
            "time": t.created_at.strftime("%H:%M:%S"),
        }
        for t in transitions[:14]
    ]

    return JsonResponse({
        "config": {
            "algorithm": config.active_algorithm,
            "alpha": config.learning_rate_alpha,
            "gamma": config.discount_factor_gamma,
            "epsilon": round(config.exploration_epsilon, 4),
            "epsilon_min": config.epsilon_min,
            "epsilon_decay": config.epsilon_decay,
            "collab_bonus": config.collab_bonus,
            "fairness_weight": config.fairness_weight,
            "current_episode": config.current_episode,
        },
        "stats": {
            "q_cells": MARLQTable.objects.count(),
            "total_transitions": RLTransition.objects.count(),
            "agent_messages": AgentMessage.objects.count(),
            "interactions": InteractionLog.objects.count(),
        },
        "actions_meta": [
            {"key": a, "short": ACTION_META[a]["short"], "color": ACTION_META[a]["color"]}
            for a in TUTOR_ACTIONS
        ],
        "q_matrix": q_matrix,
        "curve": curve,
        "ledger": recent_ledger,
    })


@login_required
@require_POST
def api_marl_simulate(request):
    data = _parse_json(request)
    episodes = int(data.get("episodes", 10))
    subject_code = data.get("subject_code") or None
    result = run_marl_simulation(episodes=episodes, subject_code=subject_code)
    return JsonResponse(result)


# ---------------------------------------------------------------------------
# Progress & Reports API + CSV Export
# ---------------------------------------------------------------------------

@login_required
@require_GET
def api_reports(request):
    user = request.user
    _ensure_student_mastery(user)
    evals = EvaluationRecord.objects.filter(student=user).select_related("subject", "module").order_by("-created_at")[:30]
    masteries = StudentMastery.objects.filter(student=user).select_related("subject").order_by("subject__order")
    return JsonResponse({
        "mastery_summary": [
            {
                "code": m.subject.code,
                "title": m.subject.title,
                "mastery": round(m.mastery_score, 1),
                "accuracy": round(m.accuracy_rate, 1),
                "engagement": round(m.engagement_score, 1),
                "collaboration": round(m.collaboration_score, 1),
                "attempts": m.attempts_count,
                "correct": m.correct_count,
                "avg_seconds": round(m.avg_response_seconds, 1),
                "trend": m.trend,
            }
            for m in masteries
        ],
        "evaluations": [
            {
                "id": e.id,
                "date": e.created_at.strftime("%Y-%m-%d %H:%M"),
                "subject": e.subject.code,
                "module": e.module.title if e.module else e.subject.title,
                "score_pct": round(e.score_pct, 1),
                "reward": round(e.reward_earned, 2),
                "strengths": e.strengths,
                "weak_areas": e.weak_areas or "None detected",
                "recommended_action": ACTION_META.get(e.recommended_action, {}).get("short", e.recommended_action),
                "feedback": e.feedback_text,
            }
            for e in evals
        ],
    })


@login_required
@require_GET
def api_export_csv(request):
    user = request.user
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="marl_report_{user.username}.csv"'
    writer = csv.writer(response)
    writer.writerow(["Date", "Subject", "Module", "Score %", "RL Reward", "Recommended Action", "Feedback"])
    evals = EvaluationRecord.objects.filter(student=user).select_related("subject", "module").order_by("-created_at")
    for e in evals:
        writer.writerow([
            e.created_at.strftime("%Y-%m-%d %H:%M"),
            e.subject.code,
            e.module.title if e.module else e.subject.title,
            round(e.score_pct, 1),
            round(e.reward_earned, 2),
            ACTION_META.get(e.recommended_action, {}).get("short", e.recommended_action),
            e.feedback_text,
        ])
    return response


# ---------------------------------------------------------------------------
# Tutor Console API (Tutor & Admin roles)
# ---------------------------------------------------------------------------

@login_required
@require_GET
def api_tutor_overview(request):
    if request.user.role not in (User.ROLE_TUTOR, User.ROLE_ADMIN):
        return JsonResponse({"error": "Tutor or Administrator access required."}, status=403)

    students = User.objects.filter(role=User.ROLE_STUDENT).order_by("first_name", "username")
    roster = []
    alerts = []
    all_masteries = []

    for stu in students:
        ms = list(StudentMastery.objects.filter(student=stu).select_related("subject"))
        avg_m = round(sum(m.mastery_score for m in ms) / len(ms), 1) if ms else 0.0
        avg_eng = round(sum(m.engagement_score for m in ms) / len(ms), 1) if ms else 0.0
        all_masteries.append(avg_m)
        weakest = min(ms, key=lambda x: x.mastery_score) if ms else None
        if weakest and weakest.mastery_score < 55:
            alerts.append({
                "student": stu.full_name,
                "subject": weakest.subject.code,
                "mastery": round(weakest.mastery_score, 1),
                "trend": weakest.trend,
                "suggested_action": recommend_action(weakest)["action_label"],
            })
        roster.append({
            "id": stu.id,
            "name": stu.full_name,
            "username": stu.username,
            "initials": stu.initials,
            "color": stu.avatar_color,
            "avg_mastery": avg_m,
            "avg_engagement": avg_eng,
            "xp_points": stu.xp_points,
            "streak_days": stu.streak_days,
            "weakest_subject": weakest.subject.code if weakest else "—",
            "weakest_score": round(weakest.mastery_score, 1) if weakest else 0,
            "status": "Needs Support" if avg_m < 58 else ("Thriving" if avg_m >= 76 else "On Track"),
        })

    # Fairness index: 100 - standard deviation of student averages
    mean = sum(all_masteries) / len(all_masteries) if all_masteries else 0
    variance = sum((x - mean) ** 2 for x in all_masteries) / len(all_masteries) if all_masteries else 0
    fairness = round(max(0.0, min(100.0, 100.0 - (variance ** 0.5) * 1.4)), 1)

    subject_stats = []
    for s in Subject.objects.all():
        agg = StudentMastery.objects.filter(subject=s, student__role=User.ROLE_STUDENT).aggregate(
            m=Avg("mastery_score"), e=Avg("engagement_score"), c=Avg("collaboration_score")
        )
        subject_stats.append({
            "code": s.code,
            "title": s.title,
            "avg_mastery": round(agg["m"] or 0, 1),
            "avg_engagement": round(agg["e"] or 0, 1),
            "avg_collaboration": round(agg["c"] or 0, 1),
        })

    return JsonResponse({
        "class_avg_mastery": round(mean, 1),
        "fairness_index": fairness,
        "student_count": len(roster),
        "alert_count": len(alerts),
        "roster": roster,
        "alerts": alerts,
        "subject_stats": subject_stats,
    })


# ---------------------------------------------------------------------------
# Admin Monitoring & Hyperparameter Control API
# ---------------------------------------------------------------------------

@login_required
@require_GET
def api_admin_overview(request):
    if request.user.role != User.ROLE_ADMIN:
        return JsonResponse({"error": "Administrator access required."}, status=403)

    config = SystemConfig.get_solo()
    users = User.objects.all().order_by("role", "username")
    return JsonResponse({
        "system": {
            "database_engine": connection.vendor.upper(),
            "total_users": users.count(),
            "total_subjects": Subject.objects.count(),
            "total_modules": LearningModule.objects.count(),
            "total_questions": QuizQuestion.objects.count(),
            "total_interactions": InteractionLog.objects.count(),
            "total_transitions": RLTransition.objects.count(),
            "q_table_entries": MARLQTable.objects.count(),
            "pod_count": CollaborationPod.objects.count(),
        },
        "config": {
            "active_algorithm": config.active_algorithm,
            "learning_rate_alpha": config.learning_rate_alpha,
            "discount_factor_gamma": config.discount_factor_gamma,
            "exploration_epsilon": round(config.exploration_epsilon, 4),
            "collab_bonus": config.collab_bonus,
            "fairness_weight": config.fairness_weight,
            "current_episode": config.current_episode,
        },
        "users": [
            {
                "id": u.id,
                "username": u.username,
                "full_name": u.full_name,
                "email": u.email,
                "role": u.role,
                "xp_points": u.xp_points,
                "is_active": u.is_active,
            }
            for u in users
        ],
    })


@login_required
@require_POST
def api_admin_config(request):
    if request.user.role != User.ROLE_ADMIN:
        return JsonResponse({"error": "Administrator access required."}, status=403)

    config = SystemConfig.get_solo()
    data = _parse_json(request)
    if "active_algorithm" in data and data["active_algorithm"] in ("QMIX-MARL", "IQL-Q", "MADDPG-Lite", "MAPPO-Coop"):
        config.active_algorithm = data["active_algorithm"]
    for field, lo, hi in [
        ("learning_rate_alpha", 0.01, 0.95),
        ("discount_factor_gamma", 0.10, 0.99),
        ("exploration_epsilon", 0.01, 0.90),
        ("collab_bonus", 0.0, 2.5),
        ("fairness_weight", 0.0, 1.0),
    ]:
        if field in data:
            try:
                setattr(config, field, round(max(lo, min(hi, float(data[field]))), 4))
            except (TypeError, ValueError):
                pass
    config.save()

    AgentMessage.objects.create(
        source_agent="coordinator",
        target_agent="tutor",
        message_type="config_update",
        payload_summary=f"Admin updated policy: {config.active_algorithm} (α={config.learning_rate_alpha}, γ={config.discount_factor_gamma}, ε={config.exploration_epsilon}).",
        metric_value=config.learning_rate_alpha,
    )
    return JsonResponse({"status": "saved", "config": {
        "active_algorithm": config.active_algorithm,
        "learning_rate_alpha": config.learning_rate_alpha,
        "discount_factor_gamma": config.discount_factor_gamma,
        "exploration_epsilon": config.exploration_epsilon,
        "collab_bonus": config.collab_bonus,
        "fairness_weight": config.fairness_weight,
    }})


@login_required
@require_POST
def api_admin_user_role(request, user_id):
    if request.user.role != User.ROLE_ADMIN:
        return JsonResponse({"error": "Administrator access required."}, status=403)
    target = User.objects.filter(id=user_id).first()
    if not target:
        return JsonResponse({"error": "User not found."}, status=404)
    data = _parse_json(request)
    if "role" in data and data["role"] in (User.ROLE_STUDENT, User.ROLE_TUTOR, User.ROLE_ADMIN):
        target.role = data["role"]
    if "is_active" in data:
        if target.id != request.user.id:
            target.is_active = bool(data["is_active"])
    target.save()
    return JsonResponse({"status": "updated", "role": target.role, "is_active": target.is_active})


# ---------------------------------------------------------------------------
# Profile API
# ---------------------------------------------------------------------------

@login_required
@require_POST
def api_update_profile(request):
    user = request.user
    data = _parse_json(request)
    full_name = (data.get("full_name") or "").strip()
    if full_name:
        parts = full_name.split(" ", 1)
        user.first_name = parts[0]
        user.last_name = parts[1] if len(parts) > 1 else ""
    if "learning_style" in data and data["learning_style"] in dict(User.STYLE_CHOICES):
        user.learning_style = data["learning_style"]
    if "department" in data:
        user.department = str(data["department"])[:100]
    if "semester" in data:
        user.semester = str(data["semester"])[:40]
    if "bio" in data:
        user.bio = str(data["bio"])[:280]
    if "target_mastery" in data:
        try:
            user.target_mastery = max(50, min(100, int(data["target_mastery"])))
        except (TypeError, ValueError):
            pass
    user.save()
    return JsonResponse({
        "status": "saved",
        "user": {
            "full_name": user.full_name,
            "initials": user.initials,
            "learning_style": user.learning_style,
            "department": user.department,
            "semester": user.semester,
            "bio": user.bio,
            "target_mastery": user.target_mastery,
        },
    })
