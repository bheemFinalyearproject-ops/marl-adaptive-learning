"""Blocks 3–6: Multi-Agent Reinforcement Learning (MARL) Engine.

Implements four cooperating agents in a shared educational environment:
  1. Student Agent     - Models learner state, knowledge vector & readiness
  2. Tutor Agent       - Q-Learning policy selecting optimal teaching action
  3. Evaluator Agent   - Computes multi-objective reward & formative feedback
  4. Coordinator Agent - Balances classroom fairness, peer pods & QMIX value mixing
"""
import math
import random
from typing import Dict, List, Optional, Tuple

from django.db import transaction
from django.utils import timezone

from learning.models import (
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
from learning.services.preprocessing import clean_response_time, encode_state

TUTOR_ACTIONS: List[str] = [
    "assign_easy_review",
    "assign_medium_practice",
    "assign_hard_challenge",
    "give_worked_example",
    "trigger_peer_session",
    "micro_recap_hint",
]

ACTION_META: Dict[str, Dict[str, str]] = {
    "assign_easy_review": {
        "label": "Foundation Review",
        "difficulty": "easy",
        "short": "Easy Review",
        "description": "Reinforce core concepts with lower-friction practice to rebuild confidence.",
        "color": "#0369A1",
    },
    "assign_medium_practice": {
        "label": "Applied Practice",
        "difficulty": "medium",
        "short": "Applied Practice",
        "description": "Target the zone of proximal development with applied scenario problems.",
        "color": "#0F766E",
    },
    "assign_hard_challenge": {
        "label": "Mastery Challenge",
        "difficulty": "hard",
        "short": "Hard Challenge",
        "description": "Push depth and generalization using multi-step analytical challenges.",
        "color": "#B45309",
    },
    "give_worked_example": {
        "label": "Worked Example Walkthrough",
        "difficulty": "easy",
        "short": "Worked Example",
        "description": "Walk through a step-by-step solved example before the next assessment.",
        "color": "#475569",
    },
    "trigger_peer_session": {
        "label": "Peer Pod Collaboration",
        "difficulty": "medium",
        "short": "Peer Pod",
        "description": "Pair with a balanced peer pod to explain concepts and boost retention.",
        "color": "#15803D",
    },
    "micro_recap_hint": {
        "label": "Micro Concept Recap",
        "difficulty": "easy",
        "short": "Micro Recap",
        "description": "Deliver a focused 3-minute recap addressing the detected weak area.",
        "color": "#64748B",
    },
}


def get_q_row(state_key: str, agent_role: str = "tutor") -> Dict[str, float]:
    """Return Q-values for every Tutor action at the given state."""
    existing = {
        row.action: row.q_value
        for row in MARLQTable.objects.filter(state_key=state_key, agent_role=agent_role)
    }
    return {action: round(existing.get(action, 0.0), 4) for action in TUTOR_ACTIONS}


def _save_q_value(state_key: str, action: str, new_q: float, agent_role: str = "tutor") -> MARLQTable:
    obj, created = MARLQTable.objects.get_or_create(
        state_key=state_key,
        action=action,
        agent_role=agent_role,
        defaults={"q_value": round(new_q, 4), "visit_count": 1},
    )
    if not created:
        obj.q_value = round(new_q, 4)
        obj.visit_count += 1
        obj.save(update_fields=["q_value", "visit_count", "updated_at"])
    return obj


def _prior_bias(action: str, mastery_score: float, engagement_score: float, trend: str) -> float:
    """Domain-informed shaping prior so cold-start states stay pedagogically sensible."""
    if mastery_score < 45:
        return {
            "assign_easy_review": 0.9,
            "give_worked_example": 1.1,
            "micro_recap_hint": 0.7,
            "trigger_peer_session": 0.5,
            "assign_medium_practice": 0.1,
            "assign_hard_challenge": -0.6,
        }[action]
    if mastery_score < 72:
        bonus = 0.85 if engagement_score < 55 else 0.35
        return {
            "assign_medium_practice": 1.0,
            "trigger_peer_session": bonus + (0.45 if trend == "dropping" else 0.1),
            "give_worked_example": 0.55 if trend == "dropping" else 0.25,
            "assign_easy_review": 0.2,
            "micro_recap_hint": 0.3,
            "assign_hard_challenge": 0.4,
        }[action]
    return {
        "assign_hard_challenge": 1.25,
        "trigger_peer_session": 0.75,  # mentoring others reinforces mastery
        "assign_medium_practice": 0.65,
        "give_worked_example": 0.1,
        "micro_recap_hint": -0.1,
        "assign_easy_review": -0.25,
    }[action]


def recommend_action(mastery: StudentMastery, explore: bool = False) -> Dict:
    """Tutor Agent selects next best action with full interpretable Q-value breakdown."""
    config = SystemConfig.get_solo()
    state_key, features = encode_state(mastery)
    raw_q = get_q_row(state_key)

    # Combine learned Q-values with cold-start pedagogical heuristic if unvisited
    scored = {}
    for action in TUTOR_ACTIONS:
        q_val = raw_q[action]
        bias = _prior_bias(action, mastery.mastery_score, mastery.engagement_score, mastery.trend)
        scored[action] = round(q_val if abs(q_val) > 1e-4 else bias * 0.5, 4)

    epsilon = config.exploration_epsilon
    explored = False
    if explore and random.random() < epsilon:
        chosen_action = random.choice(TUTOR_ACTIONS)
        explored = True
    else:
        chosen_action = max(scored, key=scored.get)

    # Softmax confidence over candidate actions for interpretability
    max_s = max(scored.values())
    exps = {a: math.exp((v - max_s) * 1.15) for a, v in scored.items()}
    denom = sum(exps.values()) or 1.0
    probabilities = {a: round((exps[a] / denom) * 100.0, 1) for a in TUTOR_ACTIONS}

    meta = ACTION_META[chosen_action]
    target_module = (
        LearningModule.objects.filter(subject=mastery.subject, difficulty=meta["difficulty"])
        .order_by("order")
        .first()
        or LearningModule.objects.filter(subject=mastery.subject).order_by("order").first()
    )

    why = (
        f"State `{state_key}` shows {mastery.mastery_score:.0f}% mastery "
        f"({features['mastery_band']}) with {features['engagement_band']} engagement "
        f"and {mastery.trend} trend. "
        f"Tutor Agent {'explored' if explored else 'selected'} {meta['label']} "
        f"(Q={scored[chosen_action]:+.3f}, policy confidence {probabilities[chosen_action]:.0f}%)."
    )

    return {
        "state_key": state_key,
        "features": features,
        "action": chosen_action,
        "action_label": meta["label"],
        "action_short": meta["short"],
        "action_color": meta["color"],
        "description": meta["description"],
        "difficulty": meta["difficulty"],
        "confidence": probabilities[chosen_action],
        "explored": explored,
        "q_values": [
            {
                "action": a,
                "label": ACTION_META[a]["short"],
                "q_value": scored[a],
                "raw_q": raw_q[a],
                "probability": probabilities[a],
                "color": ACTION_META[a]["color"],
                "selected": a == chosen_action,
            }
            for a in sorted(TUTOR_ACTIONS, key=lambda x: scored[x], reverse=True)
        ],
        "rationale": why,
        "recommended_module": {
            "id": target_module.id,
            "title": target_module.title,
            "difficulty": target_module.difficulty,
            "duration_minutes": target_module.duration_minutes,
        }
        if target_module
        else None,
    }


def compute_reward(
    is_correct: bool,
    difficulty: str,
    response_time_seconds: float,
    used_hint: bool,
    mastery_delta: float,
    collab_event: bool = False,
) -> Tuple[float, Dict[str, float]]:
    """Evaluator Agent: Multi-objective reinforcement reward function."""
    config = SystemConfig.get_solo()
    correctness_r = 2.0 if is_correct else -0.75
    diff_bonus = {"easy": 0.25, "medium": 0.65, "hard": 1.15}.get(difficulty, 0.5)
    if not is_correct:
        diff_bonus = -0.15 if difficulty == "easy" else 0.0

    # Reward focused pacing (neither instant guessing nor stalling)
    if 4.0 <= response_time_seconds <= 35.0 and is_correct:
        time_bonus = 0.45
    elif response_time_seconds < 4.0:
        time_bonus = -0.25
    else:
        time_bonus = 0.05 if is_correct else -0.15

    hint_penalty = -0.35 if used_hint else 0.0
    mastery_bonus = round(max(-0.5, min(1.2, mastery_delta * 0.12)), 3)
    collab_r = round(config.collab_bonus, 3) if collab_event else 0.0

    breakdown = {
        "correctness": round(correctness_r, 3),
        "difficulty_bonus": round(diff_bonus, 3),
        "time_efficiency": round(time_bonus, 3),
        "mastery_delta": mastery_bonus,
        "hint_penalty": round(hint_penalty, 3),
        "collaboration_bonus": collab_r,
    }
    total = round(sum(breakdown.values()), 3)
    return total, breakdown


def _compute_qmix_total(q_tutor: float, mastery_score: float, engagement_score: float, fairness_weight: float) -> float:
    """QMIX-inspired monotonic mixing over individual agent utilities."""
    u_student = (mastery_score / 100.0) * 1.5
    u_engagement = (engagement_score / 100.0) * 1.1
    u_coordinator = fairness_weight * (1.0 - abs(mastery_score - 70.0) / 100.0)
    # Monotonic positive weights ensure IGM (Individual-Global-Max) property
    return round(0.55 * q_tutor + 0.25 * u_student + 0.12 * u_engagement + 0.08 * u_coordinator, 4)


def _difficulty_to_action(difficulty: str) -> str:
    return {
        "easy": "assign_easy_review",
        "medium": "assign_medium_practice",
        "hard": "assign_hard_challenge",
    }.get(difficulty, "assign_medium_practice")


@transaction.atomic
def process_quiz_answer(
    student: User,
    question: QuizQuestion,
    selected_index: int,
    response_time_seconds: float,
    used_hint: bool = False,
) -> Dict:
    """Full end-to-end MARL step triggered when a student answers a quiz question."""
    config = SystemConfig.get_solo()
    subject = question.subject
    module = question.module
    clean_time = clean_response_time(response_time_seconds)
    is_correct = int(selected_index) == int(question.correct_index)

    mastery, _ = StudentMastery.objects.get_or_create(
        student=student,
        subject=subject,
        defaults={
            "mastery_score": 45.0,
            "engagement_score": 70.0,
            "accuracy_rate": 50.0,
            "collaboration_score": 55.0,
        },
    )

    # 1. Pre-state encoding (Block 2)
    prev_state, prev_features = encode_state(mastery)
    prev_mastery = mastery.mastery_score

    # 2. Update Student Agent mastery & behavioral metrics
    mastery.attempts_count += 1
    if is_correct:
        mastery.correct_count += 1
        mastery.streak_count += 1
    else:
        mastery.streak_count = 0
    if used_hint:
        mastery.hints_used += 1

    diff_gain = {"easy": 3.2, "medium": 5.2, "hard": 7.4}.get(question.difficulty, 4.8)
    if is_correct:
        gain = diff_gain * (0.75 if used_hint else 1.0)
        mastery.mastery_score = round(min(99.0, prev_mastery + gain), 2)
        mastery.engagement_score = round(min(99.0, mastery.engagement_score + 2.4), 2)
    else:
        drop = 2.6 if question.difficulty == "easy" else 1.6
        mastery.mastery_score = round(max(12.0, prev_mastery - drop), 2)
        mastery.engagement_score = round(max(25.0, mastery.engagement_score - (0.8 if used_hint else 1.8)), 2)

    mastery.accuracy_rate = round((mastery.correct_count / max(1, mastery.attempts_count)) * 100.0, 2)
    mastery.avg_response_seconds = round(
        0.7 * mastery.avg_response_seconds + 0.3 * clean_time, 2
    )
    delta = mastery.mastery_score - prev_mastery
    if delta >= 1.5 or mastery.streak_count >= 2:
        mastery.trend = StudentMastery.TREND_RISING
    elif delta <= -1.2:
        mastery.trend = StudentMastery.TREND_DROPPING
    else:
        mastery.trend = StudentMastery.TREND_STEADY
    mastery.save()

    # 3. Post-state encoding (Block 2)
    next_state, next_features = encode_state(mastery)

    # 4. Log raw interaction + normalized features (Block 1 & 2)
    InteractionLog.objects.create(
        student=student,
        subject=subject,
        module=module,
        question=question,
        interaction_type="quiz_answer",
        difficulty=question.difficulty,
        selected_index=selected_index,
        is_correct=is_correct,
        response_time_seconds=clean_time,
        used_hint=used_hint,
        normalized_features=next_features,
    )

    # 5. Evaluator Agent computes multi-objective reward (Block 5)
    reward, breakdown = compute_reward(
        is_correct=is_correct,
        difficulty=question.difficulty,
        response_time_seconds=clean_time,
        used_hint=used_hint,
        mastery_delta=delta,
    )

    # 6. Reinforcement Learning Bellman Q-Update (Block 4)
    action = _difficulty_to_action(question.difficulty)
    current_q_row = get_q_row(prev_state)
    q_before = current_q_row[action]
    next_q_row = get_q_row(next_state)
    max_next_q = max(next_q_row.values()) if next_q_row else 0.0

    alpha = config.learning_rate_alpha
    gamma = config.discount_factor_gamma
    td_target = reward + gamma * max_next_q
    td_error = round(td_target - q_before, 4)
    q_after = round(q_before + alpha * td_error, 4)
    _save_q_value(prev_state, action, q_after)

    q_total_mix = _compute_qmix_total(
        q_after, mastery.mastery_score, mastery.engagement_score, config.fairness_weight
    )

    config.current_episode += 1
    config.exploration_epsilon = round(
        max(config.epsilon_min, config.exploration_epsilon * config.epsilon_decay), 4
    )
    config.save(update_fields=["current_episode", "exploration_epsilon", "updated_at"])

    # Update XP & streak
    xp_gain = int(max(5, round((question.points if is_correct else 6) + max(0, reward * 4))))
    student.xp_points += xp_gain
    student.last_active_date = timezone.now().date()
    student.save(update_fields=["xp_points", "last_active_date"])

    # 7. Get updated recommendation from Tutor Agent (Block 6)
    next_rec = recommend_action(mastery, explore=False)

    rationale = (
        f"Bellman update α={alpha}, γ={gamma}: Q({prev_state}, {action}) "
        f"{q_before:+.3f} → {q_after:+.3f} (TD error {td_error:+.3f}, R={reward:+.2f})."
    )
    transition = RLTransition.objects.create(
        student=student,
        subject=subject,
        episode_number=config.current_episode,
        state_key=prev_state,
        action=action,
        reward=reward,
        reward_breakdown=breakdown,
        next_state_key=next_state,
        q_before=q_before,
        q_after=q_after,
        td_error=td_error,
        epsilon=config.exploration_epsilon,
        q_total_mix=q_total_mix,
        algorithm=config.active_algorithm,
        is_simulation=False,
        rationale=rationale,
    )

    # 8. Evaluation Record (Block 5)
    feedback = (
        f"Strong response on {module.title}. Your mastery climbed {delta:+.1f}% "
        f"and the Tutor Agent recommends {next_rec['action_label']} next."
        if is_correct
        else f"Good attempt on {module.title}. Review the explanation below — "
        f"Tutor Agent shifted next step to {next_rec['action_label']} to close the gap."
    )
    EvaluationRecord.objects.create(
        student=student,
        subject=subject,
        module=module,
        score_pct=100.0 if is_correct else 0.0,
        reward_earned=reward,
        feedback_text=feedback,
        strengths="Quick concept recall" if (is_correct and clean_time < 30) else ("Steady effort" if is_correct else "Persistence & exploration"),
        weak_areas="" if is_correct else f"{module.title} ({question.difficulty})",
        recommended_action=next_rec["action"],
    )

    # 9. Multi-Agent Message Bus (Block 3)
    AgentMessage.objects.bulk_create([
        AgentMessage(
            student=student,
            subject=subject,
            source_agent="student",
            target_agent="evaluator",
            message_type="quiz_submission",
            payload_summary=f"Submitted {subject.code} ({question.difficulty}) answer in {clean_time:.1f}s ({'hint used' if used_hint else 'independent'}).",
            metric_value=1.0 if is_correct else 0.0,
        ),
        AgentMessage(
            student=student,
            subject=subject,
            source_agent="evaluator",
            target_agent="tutor",
            message_type="reward_signal",
            payload_summary=f"Computed reward R={reward:+.2f} for {student.first_name or student.username}; mastery {prev_mastery:.1f}% → {mastery.mastery_score:.1f}%.",
            metric_value=reward,
        ),
        AgentMessage(
            student=student,
            subject=subject,
            source_agent="tutor",
            target_agent="coordinator",
            message_type="policy_update",
            payload_summary=f"Updated Q({action}) to {q_after:+.3f} (TD={td_error:+.3f}). Next best action: {next_rec['action_short']}.",
            metric_value=q_after,
        ),
        AgentMessage(
            student=student,
            subject=subject,
            source_agent="coordinator",
            target_agent="student",
            message_type="adaptation",
            payload_summary=f"Balanced curriculum via QMIX Q_tot={q_total_mix:+.3f}; assigned {next_rec['action_label']}.",
            metric_value=q_total_mix,
        ),
    ])

    return {
        "is_correct": is_correct,
        "correct_index": question.correct_index,
        "explanation": question.explanation,
        "reward": reward,
        "reward_breakdown": breakdown,
        "xp_gained": xp_gain,
        "total_xp": student.xp_points,
        "mastery_before": prev_mastery,
        "mastery_after": mastery.mastery_score,
        "mastery_delta": round(delta, 2),
        "engagement_score": mastery.engagement_score,
        "state_before": prev_state,
        "state_after": next_state,
        "q_before": q_before,
        "q_after": q_after,
        "td_error": td_error,
        "q_total_mix": q_total_mix,
        "episode_number": transition.episode_number,
        "next_recommendation": next_rec,
        "feedback_text": feedback,
    }


@transaction.atomic
def process_collaboration_contribution(student: User, pod: CollaborationPod, content: str) -> Dict:
    """Award real cooperative MARL reward when a learner collaborates in a Peer Pod."""
    config = SystemConfig.get_solo()
    membership, _ = PodMembership.objects.get_or_create(
        pod=pod, student=student, defaults={"pod_role": "peer"}
    )
    membership.contributions += 1
    membership.save(update_fields=["contributions"])

    msg = PodMessage.objects.create(
        pod=pod,
        sender=student,
        sender_label=student.full_name,
        is_agent_tip=False,
        content=content.strip(),
    )

    pod.synergy_score = round(min(99.0, pod.synergy_score + 1.8), 1)
    pod.save(update_fields=["synergy_score"])

    mastery, _ = StudentMastery.objects.get_or_create(
        student=student, subject=pod.subject, defaults={"mastery_score": 48.0}
    )
    prev_state, _ = encode_state(mastery)
    mastery.collaboration_score = round(min(99.0, mastery.collaboration_score + 3.5), 2)
    mastery.engagement_score = round(min(99.0, mastery.engagement_score + 1.8), 2)
    mastery.mastery_score = round(min(99.0, mastery.mastery_score + 0.8), 2)
    mastery.save()
    next_state, _ = encode_state(mastery)

    reward = round(config.collab_bonus + 0.45, 3)
    action = "trigger_peer_session"
    q_before = get_q_row(prev_state)[action]
    max_next = max(get_q_row(next_state).values())
    q_after = round(q_before + config.learning_rate_alpha * (reward + config.discount_factor_gamma * max_next - q_before), 4)
    _save_q_value(prev_state, action, q_after)

    student.xp_points += 18
    student.save(update_fields=["xp_points"])

    RLTransition.objects.create(
        student=student,
        subject=pod.subject,
        episode_number=config.current_episode,
        state_key=prev_state,
        action=action,
        reward=reward,
        reward_breakdown={"collaboration_bonus": config.collab_bonus, "peer_knowledge_share": 0.45},
        next_state_key=next_state,
        q_before=q_before,
        q_after=q_after,
        td_error=round(q_after - q_before, 4),
        epsilon=config.exploration_epsilon,
        q_total_mix=_compute_qmix_total(q_after, mastery.mastery_score, mastery.engagement_score, config.fairness_weight),
        algorithm=config.active_algorithm,
        is_simulation=False,
        rationale=f"Peer pod contribution in '{pod.name}' boosted group synergy to {pod.synergy_score:.1f}%.",
    )

    AgentMessage.objects.create(
        student=student,
        subject=pod.subject,
        source_agent="coordinator",
        target_agent="tutor",
        message_type="peer_synergy",
        payload_summary=f"{student.first_name or student.username} contributed to {pod.name}; synergy now {pod.synergy_score:.1f}% (+{reward:.2f} cooperative reward).",
        metric_value=pod.synergy_score,
    )

    # Occasional intelligent Tutor Agent prompt inside the pod
    if membership.contributions % 2 == 1:
        PodMessage.objects.create(
            pod=pod,
            sender=None,
            sender_label="Tutor Agent",
            is_agent_tip=True,
            content=f"Great insight on {pod.topic_focus}! Try comparing how this concept changes when mastery moves from developing to proficient.",
        )

    return {
        "message": {
            "id": msg.id,
            "sender_label": msg.sender_label,
            "is_agent_tip": msg.is_agent_tip,
            "content": msg.content,
            "created_at": msg.created_at.strftime("%H:%M"),
        },
        "synergy_score": pod.synergy_score,
        "reward": reward,
        "xp_gained": 18,
        "collaboration_score": mastery.collaboration_score,
    }


@transaction.atomic
def run_marl_simulation(episodes: int = 12, subject_code: Optional[str] = None) -> Dict:
    """Block 4: Run N real multi-agent Q-learning training episodes against synthetic learners.

    Updates the actual persisted MARLQTable and writes learning curve RLTransitions.
    """
    episodes = max(1, min(60, int(episodes)))
    config = SystemConfig.get_solo()
    subjects = list(Subject.objects.filter(code=subject_code) if subject_code else Subject.objects.all())
    if not subjects:
        return {"episodes_run": 0, "curve": []}

    alpha = config.learning_rate_alpha
    gamma = config.discount_factor_gamma
    epsilon = config.exploration_epsilon
    curve = []
    total_td = 0.0

    # Local Q-cache to minimize DB roundtrips while persisting exact final updates
    q_cache: Dict[str, Dict[str, float]] = {}

    def _get(sk: str) -> Dict[str, float]:
        if sk not in q_cache:
            q_cache[sk] = get_q_row(sk)
        return q_cache[sk]

    for i in range(episodes):
        subj = random.choice(subjects)
        sim_mastery = random.uniform(28.0, 86.0)
        sim_eng = random.uniform(40.0, 92.0)
        trend = random.choice(["rising", "steady", "dropping"])
        m_band = "novice" if sim_mastery < 45 else ("developing" if sim_mastery < 72 else "proficient")
        e_band = "low" if sim_eng < 48 else ("moderate" if sim_eng < 76 else "high")
        state = f"{subj.code}|{m_band}|{e_band}|{trend}"

        q_row = _get(state)
        if random.random() < epsilon:
            action = random.choice(TUTOR_ACTIONS)
        else:
            action = max(q_row, key=q_row.get)

        # Simulated environment transition probability conditioned on pedagogical match
        match_quality = _prior_bias(action, sim_mastery, sim_eng, trend)
        success_prob = max(0.18, min(0.95, 0.55 + match_quality * 0.25))
        is_correct = random.random() < success_prob
        delta = random.uniform(2.5, 6.5) if is_correct else -random.uniform(0.5, 2.5)
        next_m = max(15.0, min(98.0, sim_mastery + delta))
        next_e = max(25.0, min(98.0, sim_eng + (random.uniform(1.0, 4.0) if action == "trigger_peer_session" or is_correct else -1.5)))
        nm_band = "novice" if next_m < 45 else ("developing" if next_m < 72 else "proficient")
        ne_band = "low" if next_e < 48 else ("moderate" if next_e < 76 else "high")
        n_trend = "rising" if delta > 2 else ("dropping" if delta < -0.8 else "steady")
        next_state = f"{subj.code}|{nm_band}|{ne_band}|{n_trend}"

        diff = ACTION_META[action]["difficulty"]
        reward, breakdown = compute_reward(
            is_correct=is_correct,
            difficulty=diff,
            response_time_seconds=random.uniform(10.0, 32.0),
            used_hint=(action == "micro_recap_hint"),
            mastery_delta=delta,
            collab_event=(action == "trigger_peer_session"),
        )

        q_before = q_row[action]
        max_next_q = max(_get(next_state).values())
        td_error = round(reward + gamma * max_next_q - q_before, 4)
        q_after = round(q_before + alpha * td_error, 4)
        q_row[action] = q_after
        _save_q_value(state, action, q_after)

        config.current_episode += 1
        epsilon = round(max(config.epsilon_min, epsilon * config.epsilon_decay), 4)
        q_tot = _compute_qmix_total(q_after, next_m, next_e, config.fairness_weight)
        total_td += abs(td_error)

        RLTransition.objects.create(
            student=None,
            subject=subj,
            episode_number=config.current_episode,
            state_key=state,
            action=action,
            reward=reward,
            reward_breakdown=breakdown,
            next_state_key=next_state,
            q_before=q_before,
            q_after=q_after,
            td_error=td_error,
            epsilon=epsilon,
            q_total_mix=q_tot,
            algorithm=config.active_algorithm,
            is_simulation=True,
            rationale=f"Simulated cooperative episode #{config.current_episode} in {subj.code}.",
        )
        curve.append({
            "episode": config.current_episode,
            "reward": reward,
            "td_error": abs(td_error),
            "q_total_mix": q_tot,
            "action": action,
            "state": state,
        })

    config.exploration_epsilon = epsilon
    config.save(update_fields=["current_episode", "exploration_epsilon", "updated_at"])

    avg_reward = round(sum(c["reward"] for c in curve) / len(curve), 3)
    avg_td = round(total_td / len(curve), 3)

    AgentMessage.objects.create(
        source_agent="coordinator",
        target_agent="tutor",
        message_type="simulation_complete",
        payload_summary=f"Completed {episodes} cooperative MARL episodes (avg reward {avg_reward:+.2f}, avg |TD| {avg_td:.3f}, ε={epsilon:.3f}).",
        metric_value=avg_reward,
    )

    return {
        "episodes_run": episodes,
        "current_episode": config.current_episode,
        "avg_reward": avg_reward,
        "avg_td_error": avg_td,
        "epsilon": epsilon,
        "curve": curve,
    }
