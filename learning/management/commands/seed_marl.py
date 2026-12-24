"""Idempotent seed command populating curriculum, users, peer pods, and trained MARL state."""
from datetime import timedelta
import random

from django.core.management.base import BaseCommand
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
from learning.services.marl_engine import run_marl_simulation


SUBJECTS_DATA = [
    {
        "code": "ML",
        "title": "Machine Learning",
        "description": "Supervised and unsupervised learning, regularization, feature engineering, and evaluation metrics.",
        "accent_color": "#0F766E",
        "order": 1,
        "modules": [
            {
                "title": "Gradient Descent & Loss Surfaces",
                "difficulty": "easy",
                "duration_minutes": 14,
                "summary": "Understand how iterative gradient steps minimize convex and non-convex loss functions.",
                "key_concepts": ["Learning Rate", "MSE vs Cross-Entropy", "Convergence", "Mini-batch SGD"],
                "worked_example": "Given f(w) = (w - 4)², f'(w) = 2(w - 4). Starting at w₀ = 0 with α = 0.25: w₁ = 0 - 0.25(-8) = 2.0, cutting the distance to optimum in half.",
                "questions": [
                    {
                        "prompt": "What typically happens if the learning rate α in gradient descent is set far too high?",
                        "options": [
                            "Training loss oscillates wildly or diverges",
                            "The model converges instantly to the global minimum",
                            "Gradient norms become permanently zero",
                            "Validation accuracy is guaranteed to improve",
                        ],
                        "correct_index": 0,
                        "hint_text": "Think about taking giant steps across a narrow valley.",
                        "explanation": "Oversized steps overshoot the minimum on opposite walls of the loss valley, causing divergence or oscillation.",
                    },
                    {
                        "prompt": "Which loss function is standard for binary classification with a sigmoid output?",
                        "options": [
                            "Binary Cross-Entropy (Log Loss)",
                            "Mean Absolute Error",
                            "Hinge Margin Squared",
                            "Euclidean Cluster Distance",
                        ],
                        "correct_index": 0,
                        "hint_text": "It measures divergence between predicted probabilities and {0,1} labels.",
                        "explanation": "Binary cross-entropy penalizes confident wrong probability predictions smoothly and keeps optimization well-behaved with sigmoid.",
                    },
                ],
            },
            {
                "title": "Bias–Variance & Regularization",
                "difficulty": "medium",
                "duration_minutes": 18,
                "summary": "Diagnose overfitting vs underfitting and apply L1, L2, and cross-validation effectively.",
                "key_concepts": ["L1 Lasso", "L2 Ridge", "K-Fold CV", "Generalization Gap"],
                "worked_example": "If training accuracy is 98% and 5-fold CV accuracy is 71%, high variance (overfitting) dominates. Increase λ in L2 penalty (λ||w||₂²) or gather more diverse samples.",
                "questions": [
                    {
                        "prompt": "A model achieves 99% training accuracy but only 68% validation accuracy. What is the primary diagnosis?",
                        "options": [
                            "High variance (overfitting)",
                            "High bias (underfitting)",
                            "Optimal generalization",
                            "Label encoding overflow",
                        ],
                        "correct_index": 0,
                        "hint_text": "Compare the wide gap between training and unseen validation scores.",
                        "explanation": "Memorizing training noise yields near-perfect train performance with poor unseen generalization — classic overfitting.",
                    },
                    {
                        "prompt": "Which property uniquely distinguishes L1 (Lasso) regularization from L2 (Ridge)?",
                        "options": [
                            "It drives some feature weights to exact zero for sparsity",
                            "It always preserves every feature weight as non-zero",
                            "It increases model complexity linearly",
                            "It only works on unsupervised clustering tasks",
                        ],
                        "correct_index": 0,
                        "hint_text": "Consider the diamond corners of the L1 constraint region.",
                        "explanation": "The non-differentiable corners of the L1 ball promote exact zero coefficients, performing embedded feature selection.",
                    },
                ],
            },
            {
                "title": "Ensemble Boosting & Calibration",
                "difficulty": "hard",
                "duration_minutes": 22,
                "summary": "Contrast bagging vs gradient boosting, residual fitting, and probability calibration.",
                "key_concepts": ["Sequential Residuals", "Random Forest vs XGBoost", "Brier Score", "Platt Scaling"],
                "worked_example": "Gradient boosting fits each shallow tree hₜ(x) to the negative gradient rₜ = y - Fₜ₋₁(x) and updates Fₜ(x) = Fₜ₋₁(x) + η·hₜ(x).",
                "questions": [
                    {
                        "prompt": "In gradient boosting, what does each newly added weak learner primarily fit?",
                        "options": [
                            "The negative gradient (pseudo-residuals) of the current loss",
                            "A completely independent bootstrap sample ignoring prior errors",
                            "Only the correctly classified majority instances",
                            "The raw unlabelled feature covariance matrix",
                        ],
                        "correct_index": 0,
                        "hint_text": "Boosting performs gradient descent in function space.",
                        "explanation": "Each tree corrects remaining errors by approximating the negative gradient of the ensemble loss with respect to current predictions.",
                    },
                    {
                        "prompt": "Why does Random Forest reduce variance without dramatically increasing bias?",
                        "options": [
                            "It averages deep decorrelated trees trained on bagged samples & feature subsets",
                            "It uses depth-1 decision stumps trained sequentially",
                            "It deletes all validation folds during split search",
                            "It constrains all trees to use identical root splits",
                        ],
                        "correct_index": 0,
                        "hint_text": "Remember the variance of averaging weakly correlated estimators.",
                        "explanation": "Bagging plus random feature subsampling decorrelates trees, shrinking ensemble variance while preserving low bias of deep trees.",
                    },
                ],
            },
        ],
    },
    {
        "code": "MARL",
        "title": "Multi-Agent RL",
        "description": "MDP foundations, Q-Learning, credit assignment, cooperative QMIX mixing, and classroom policy design.",
        "accent_color": "#0369A1",
        "order": 2,
        "modules": [
            {
                "title": "Markov Decision Processes & Rewards",
                "difficulty": "easy",
                "duration_minutes": 15,
                "summary": "Model adaptive tutoring as states, actions, transition probabilities, and discounted returns.",
                "key_concepts": ["State Tuple (S)", "Action Space (A)", "Discount Factor γ", "Reward Shaping"],
                "worked_example": "Return Gₜ = Rₜ₊₁ + γRₜ₊₂ + γ²Rₜ₊₃. With γ = 0.9, rewards of [2, 1, 1] give G₀ = 2 + 0.9 + 0.81 = 3.71.",
                "questions": [
                    {
                        "prompt": "What role does the discount factor γ ∈ [0, 1] play in Q-Learning?",
                        "options": [
                            "Controls how strongly future rewards are weighted relative to immediate rewards",
                            "Determines the exact number of hidden layers in a neural net",
                            "Encrypts student records in the SQL database",
                            "Caps the maximum number of students in a classroom",
                        ],
                        "correct_index": 0,
                        "hint_text": "Compare γ = 0 (myopic) with γ = 0.95 (long-horizon planning).",
                        "explanation": "Values near 0 make agents myopic; values near 1 emphasize long-term mastery and retention.",
                    },
                    {
                        "prompt": "Which property defines a Markov state representation?",
                        "options": [
                            "Future transitions depend only on the current state and action, not full history",
                            "Every state must always yield identical reward",
                            "Actions are always chosen purely at random",
                            "Rewards are only known after course graduation",
                        ],
                        "correct_index": 0,
                        "hint_text": "The present summarizes everything relevant about the past.",
                        "explanation": "The Markov property states P(s'|s,a,history) = P(s'|s,a), enabling compact value updates.",
                    },
                ],
            },
            {
                "title": "Tabular Q-Learning & ε-Greedy",
                "difficulty": "medium",
                "duration_minutes": 19,
                "summary": "Master temporal difference (TD) updates and balancing exploration vs exploitation.",
                "key_concepts": ["Bellman Optimality", "TD Error", "Exploration Rate ε", "Convergence"],
                "worked_example": "Q(s,a) ← 0.5 + 0.25 × [2.0 + 0.9×1.2 - 0.5] = 0.5 + 0.25×2.58 = 1.145.",
                "questions": [
                    {
                        "prompt": "In the Q-Learning update Q(s,a) ← Q(s,a) + α[r + γ max Q(s',a') − Q(s,a)], what is the bracketed term called?",
                        "options": [
                            "Temporal Difference (TD) error",
                            "Cross-entropy residual",
                            "Entropy bonus",
                            "Batch normalization shift",
                        ],
                        "correct_index": 0,
                        "hint_text": "It measures the gap between target estimate and current Q(s,a).",
                        "explanation": "The TD error δ = target − Q(s,a) drives incremental policy value improvement.",
                    },
                    {
                        "prompt": "Why does an adaptive tutoring agent use ε-greedy exploration early on?",
                        "options": [
                            "To test alternative teaching actions instead of locking onto a suboptimal early habit",
                            "To prevent the Q-table from ever updating",
                            "To deliberately lower student accuracy permanently",
                            "To remove the reward signal from evaluation",
                        ],
                        "correct_index": 0,
                        "hint_text": "Think of discovering whether peer pods outperform solo hints.",
                        "explanation": "Exploration gathers feedback on under-visited actions before decaying ε to exploit proven strategies.",
                    },
                ],
            },
            {
                "title": "QMIX & Cooperative Credit Assignment",
                "difficulty": "hard",
                "duration_minutes": 24,
                "summary": "Coordinate Student, Tutor, Evaluator, and Coordinator agents under CTDE frameworks.",
                "key_concepts": ["CTDE", "Monotonic Mixing", "IGM Principle", "Non-stationarity"],
                "worked_example": "Q_tot = w₁·Q_tutor + w₂·Q_student + w₃·Q_coord with all wᵢ ≥ 0 guarantees maximizing each local Qᵢ maximizes Q_tot.",
                "questions": [
                    {
                        "prompt": "What key constraint does QMIX enforce on its mixing network weights?",
                        "options": [
                            "Non-negative weights ensuring monotonicity between Q_i and Q_tot",
                            "Zero weights for every cooperating agent",
                            "Strictly negative correlation between team and agent rewards",
                            "Single-agent execution without shared state",
                        ],
                        "correct_index": 0,
                        "hint_text": "This guarantees the Individual-Global-Max (IGM) consistency condition.",
                        "explanation": "Monotonicity (∂Q_tot/∂Q_i ≥ 0) lets decentralized greedy actions match the optimal joint action.",
                    },
                    {
                        "prompt": "Why is multi-agent RL fundamentally harder to stabilize than single-agent RL?",
                        "options": [
                            "Non-stationarity: other agents update policies simultaneously, shifting the environment",
                            "Multiple agents eliminate all reward signals",
                            "SQL databases cannot store more than one agent ID",
                            "Exploration is mathematically impossible with two agents",
                        ],
                        "correct_index": 0,
                        "hint_text": "From any one agent's view, its peers' changing strategies move the goalposts.",
                        "explanation": "Joint learning creates a shifting transition distribution from each agent's local perspective — the non-stationarity challenge.",
                    },
                ],
            },
        ],
    },
    {
        "code": "DSA",
        "title": "Algorithms & Structures",
        "description": "Trees, graphs, dynamic programming, and complexity analysis powering intelligent systems.",
        "accent_color": "#B45309",
        "order": 3,
        "modules": [
            {
                "title": "Hash Maps & Complexity Bounds",
                "difficulty": "easy",
                "duration_minutes": 14,
                "summary": "Analyze Big-O runtime, collision resolution, and amortized O(1) lookup structures.",
                "key_concepts": ["Big-O Notation", "Load Factor", "Separate Chaining", "Amortized Cost"],
                "worked_example": "Storing Q-values in a dictionary keyed by (state, action) gives O(1) average lookup instead of O(|S|·|A|) scanning.",
                "questions": [
                    {
                        "prompt": "What is the average-case lookup time complexity of a well-sized hash table?",
                        "options": ["O(1)", "O(n log n)", "O(n²)", "O(log n)"],
                        "correct_index": 0,
                        "hint_text": "Hashing jumps directly to a computed bucket index.",
                        "explanation": "With a good hash function and low load factor, bucket lookup runs in constant O(1) expected time.",
                    },
                    {
                        "prompt": "Which traversal visits a Binary Search Tree's nodes in sorted ascending order?",
                        "options": ["In-order (Left, Root, Right)", "Pre-order", "Post-order", "Breadth-first level order"],
                        "correct_index": 0,
                        "hint_text": "Visit smaller keys before the current node and larger keys after.",
                        "explanation": "In-order traversal respects BST ordering (left < root < right), outputting sorted keys.",
                    },
                ],
            },
            {
                "title": "Graph Shortest Paths & DAGs",
                "difficulty": "medium",
                "duration_minutes": 18,
                "summary": "Sequence prerequisites using topological sort and compute shortest paths with Dijkstra.",
                "key_concepts": ["Topological Sort", "Dijkstra", "Priority Queue", "Curriculum DAG"],
                "worked_example": "Prerequisite graphs form a DAG — topological sorting ensures foundational modules appear strictly before advanced ones.",
                "questions": [
                    {
                        "prompt": "Which algorithm efficiently orders course modules so every prerequisite appears before dependent courses?",
                        "options": [
                            "Topological Sort on a Directed Acyclic Graph (DAG)",
                            "Bubble Sort on random weights",
                            "Binary Search on unsorted IDs",
                            "K-Means Clustering",
                        ],
                        "correct_index": 0,
                        "hint_text": "Think of ordering edges u → v such that u always precedes v.",
                        "explanation": "Kahn's or DFS-based topological sort computes valid prerequisite schedules in O(V + E).",
                    },
                    {
                        "prompt": "With a binary min-heap, what is the runtime of Dijkstra's algorithm on a graph with V vertices and E edges?",
                        "options": ["O((V + E) log V)", "O(V³)", "O(E²)", "O(1)"],
                        "correct_index": 0,
                        "hint_text": "Each edge relaxation can push/update the min-heap in O(log V).",
                        "explanation": "Every vertex is popped once and edges are relaxed via heap operations giving O((V + E) log V).",
                    },
                ],
            },
            {
                "title": "Dynamic Programming & Bellman Principle",
                "difficulty": "hard",
                "duration_minutes": 21,
                "summary": "Connect optimal substructure in DP directly to Bellman backups in reinforcement learning.",
                "key_concepts": ["Memoization", "Overlapping Subproblems", "State Transition", "Tabulation"],
                "worked_example": "Both DP value iteration and RL backups reuse optimal subproblem values: V(s) = max_a [r + γV(s')].",
                "questions": [
                    {
                        "prompt": "Which two properties make a problem ideal for dynamic programming?",
                        "options": [
                            "Optimal substructure and overlapping subproblems",
                            "Randomness and independent trials",
                            "Strict linearity and zero memory",
                            "Infinite branching and no base cases",
                        ],
                        "correct_index": 0,
                        "hint_text": "Smaller sub-solutions repeat and combine into the global optimum.",
                        "explanation": "DP caches repeated subproblem solutions and combines them optimally — mirroring value iteration.",
                    },
                    {
                        "prompt": "How does memoization differ from bottom-up tabulation?",
                        "options": [
                            "Memoization is top-down recursive caching; tabulation fills an iterative table from base cases",
                            "Memoization cannot solve overlapping subproblems",
                            "Tabulation always runs exponentially slower",
                            "They require completely different recurrence relations",
                        ],
                        "correct_index": 0,
                        "hint_text": "Compare lazy recursion with eager iterative filling.",
                        "explanation": "Both avoid recomputation; memoization computes only needed states recursively while tabulation fills bottom-up.",
                    },
                ],
            },
        ],
    },
    {
        "code": "DBMS",
        "title": "Database Systems",
        "description": "Relational modeling, MySQL indexing, ACID transactions, and query optimization for AI platforms.",
        "accent_color": "#475569",
        "order": 4,
        "modules": [
            {
                "title": "Normalization & Schema Design",
                "difficulty": "easy",
                "duration_minutes": 14,
                "summary": "Eliminate redundancy and anomalies using 1NF, 2NF, 3NF, and clean foreign keys.",
                "key_concepts": ["Primary/Foreign Keys", "3NF", "Update Anomalies", "Referential Integrity"],
                "worked_example": "Splitting `marl_subjects`, `marl_learning_modules`, and `marl_student_mastery` prevents repeating subject titles across thousands of logs.",
                "questions": [
                    {
                        "prompt": "What is the primary goal of normalizing a relational database schema to 3NF?",
                        "options": [
                            "Eliminate data redundancy and prevent insert/update/delete anomalies",
                            "Force every query to use full table scans",
                            "Store all application tables inside one giant column",
                            "Remove all foreign key constraints",
                        ],
                        "correct_index": 0,
                        "hint_text": "Every non-key column should depend on the key, the whole key, and nothing but the key.",
                        "explanation": "3NF removes partial and transitive dependencies so facts are stored once consistently.",
                    },
                    {
                        "prompt": "Which constraint guarantees every mastery record references an existing valid student?",
                        "options": ["Foreign Key constraint", "LIKE operator", "ORDER BY clause", "VIEW alias"],
                        "correct_index": 0,
                        "hint_text": "It enforces referential integrity across parent and child tables.",
                        "explanation": "A foreign key rejects orphan rows whose referenced user ID does not exist.",
                    },
                ],
            },
            {
                "title": "ACID Transactions & Indexing",
                "difficulty": "medium",
                "duration_minutes": 18,
                "summary": "Keep Q-table updates atomic and accelerate analytics queries using B-Tree indexes.",
                "key_concepts": ["Atomicity", "B-Tree Index", "Composite Unique Key", "Query Plans"],
                "worked_example": "Indexing `(state_key, action)` speeds up Tutor Agent Q-table lookups from full-scan O(n) to B-Tree O(log n).",
                "questions": [
                    {
                        "prompt": "Why does our MARL engine wrap quiz submission and Q-table update inside a database transaction?",
                        "options": [
                            "Atomicity guarantees all related writes succeed together or roll back cleanly on failure",
                            "Transactions compress PNG images automatically",
                            "Transactions turn SQL into HTML templates",
                            "Transactions disable user passwords",
                        ],
                        "correct_index": 0,
                        "hint_text": "Prevent partial saves where XP updates but the Q-table does not.",
                        "explanation": "ACID atomicity avoids inconsistent state across interaction logs, mastery scores, and Q-table entries.",
                    },
                    {
                        "prompt": "What is the main trade-off of adding too many secondary indexes on a write-heavy log table?",
                        "options": [
                            "Reads accelerate, but INSERT/UPDATE operations slow down and disk usage rises",
                            "SELECT queries become strictly slower",
                            "Rows get randomly deleted",
                            "Primary keys stop working",
                        ],
                        "correct_index": 0,
                        "hint_text": "Every extra index must also be maintained on every write.",
                        "explanation": "Each secondary B-Tree consumes storage and adds write overhead during inserts and updates.",
                    },
                ],
            },
            {
                "title": "Replication & Production Scaling",
                "difficulty": "hard",
                "duration_minutes": 20,
                "summary": "Scale MySQL 8 workloads with read replicas, connection pooling, and partitioning.",
                "key_concepts": ["Read Replicas", "Connection Pooling", "Time Partitioning", "EXPLAIN ANALYZE"],
                "worked_example": "Partitioning `marl_interaction_logs` by month lets dashboard analytics prune old cold partitions effortlessly.",
                "questions": [
                    {
                        "prompt": "In a dashboard-heavy AI learning platform, what pattern scales read analytics without overloading the primary MySQL writer?",
                        "options": [
                            "Routing heavy dashboard SELECT queries to MySQL read replicas",
                            "Running DROP TABLE after every quiz",
                            "Disabling TLS across the cluster",
                            "Removing all WHERE clauses",
                        ],
                        "correct_index": 0,
                        "hint_text": "Separate OLTP quiz writes from OLAP analytics reads.",
                        "explanation": "Read replicas offload reporting and chart queries while keeping transactional quiz writes fast.",
                    },
                    {
                        "prompt": "What does `EXPLAIN` reveal about a slow SQL query?",
                        "options": [
                            "The execution plan, join order, and whether indexes or full table scans are used",
                            "The CSS color tokens used on the frontend",
                            "The user's plaintext password",
                            "The Docker image tag name",
                        ],
                        "correct_index": 0,
                        "hint_text": "Use it before guessing which index to add.",
                        "explanation": "EXPLAIN exposes index usage, estimated rows scanned, join strategies, and sorting bottlenecks.",
                    },
                ],
            },
        ],
    },
]


class Command(BaseCommand):
    help = "Seed realistic users, curriculum, peer pods, and initial trained MARL state."

    def handle(self, *args, **options):
        SystemConfig.get_solo()

        # 1. Seed Users
        users_spec = [
            ("aarav", "Aarav", "Sharma", "aarav@marl.edu", "student", "student123", "#0F766E", "practice", 1180, 9),
            ("diya", "Diya", "Patel", "diya@marl.edu", "student", "student123", "#0369A1", "collaborative", 1420, 14),
            ("rohan", "Rohan", "Verma", "rohan@marl.edu", "student", "student123", "#B45309", "visual", 910, 5),
            ("ananya", "Ananya", "Iyer", "ananya@marl.edu", "student", "student123", "#475569", "theoretical", 1290, 11),
            ("dr.meera", "Meera", "Nair", "meera.nair@marl.edu", "tutor", "tutor123", "#0F766E", "collaborative", 2400, 21),
            ("admin", "System", "Admin", "admin@marl.edu", "admin", "admin123", "#1E293B", "theoretical", 3000, 30),
        ]
        users = {}
        for uname, first, last, email, role, pwd, color, style, xp, streak in users_spec:
            u, created = User.objects.get_or_create(
                username=uname,
                defaults={
                    "first_name": first,
                    "last_name": last,
                    "email": email,
                    "role": role,
                    "avatar_color": color,
                    "learning_style": style,
                    "xp_points": xp,
                    "streak_days": streak,
                    "is_staff": role == "admin",
                    "is_superuser": role == "admin",
                    "bio": f"{role.title()} account on the MARL Adaptive Learning Platform.",
                },
            )
            if created:
                u.set_password(pwd)
                u.save()
            users[uname] = u

        # 2. Seed Subjects, Modules, Questions
        subjects = {}
        for s_data in SUBJECTS_DATA:
            subj, _ = Subject.objects.update_or_create(
                code=s_data["code"],
                defaults={
                    "title": s_data["title"],
                    "description": s_data["description"],
                    "accent_color": s_data["accent_color"],
                    "order": s_data["order"],
                },
            )
            subjects[subj.code] = subj
            for idx, m_data in enumerate(s_data["modules"], start=1):
                mod, _ = LearningModule.objects.update_or_create(
                    subject=subj,
                    title=m_data["title"],
                    defaults={
                        "difficulty": m_data["difficulty"],
                        "duration_minutes": m_data["duration_minutes"],
                        "summary": m_data["summary"],
                        "key_concepts": m_data["key_concepts"],
                        "worked_example": m_data["worked_example"],
                        "order": idx,
                    },
                )
                for q_data in m_data["questions"]:
                    QuizQuestion.objects.get_or_create(
                        module=mod,
                        prompt=q_data["prompt"],
                        defaults={
                            "subject": subj,
                            "difficulty": m_data["difficulty"],
                            "options": q_data["options"],
                            "correct_index": q_data["correct_index"],
                            "hint_text": q_data["hint_text"],
                            "explanation": q_data["explanation"],
                            "points": {"easy": 15, "medium": 25, "hard": 40}[m_data["difficulty"]],
                        },
                    )

        # 3. Seed Student Mastery Profiles (idempotent)
        mastery_matrix = {
            "aarav": {
                "ML": (74.0, 84.0, 78.0, 19.2, 76.0, 18, 14, 3, "rising"),
                "MARL": (58.0, 79.0, 64.0, 24.5, 72.0, 14, 9, 1, "rising"),
                "DSA": (82.0, 88.0, 85.0, 16.4, 80.0, 20, 17, 5, "steady"),
                "DBMS": (46.0, 62.0, 52.0, 28.0, 64.0, 12, 6, 0, "dropping"),
            },
            "diya": {
                "ML": (88.0, 91.0, 89.0, 15.0, 86.0, 24, 21, 6, "rising"),
                "MARL": (81.0, 86.0, 80.0, 18.0, 90.0, 20, 16, 4, "rising"),
                "DSA": (76.0, 82.0, 75.0, 20.5, 84.0, 16, 12, 2, "steady"),
                "DBMS": (79.0, 84.0, 81.0, 17.8, 82.0, 16, 13, 3, "rising"),
            },
            "rohan": {
                "ML": (51.0, 65.0, 55.0, 29.0, 58.0, 11, 6, 1, "steady"),
                "MARL": (42.0, 54.0, 45.0, 33.4, 52.0, 10, 4, 0, "dropping"),
                "DSA": (68.0, 74.0, 70.0, 22.1, 66.0, 14, 10, 2, "rising"),
                "DBMS": (61.0, 70.0, 64.0, 24.8, 60.0, 11, 7, 1, "steady"),
            },
            "ananya": {
                "ML": (79.0, 83.0, 80.0, 17.6, 78.0, 15, 12, 3, "steady"),
                "MARL": (84.0, 89.0, 85.0, 16.0, 82.0, 20, 17, 5, "rising"),
                "DSA": (71.0, 76.0, 73.0, 21.0, 70.0, 14, 10, 2, "steady"),
                "DBMS": (83.0, 85.0, 84.0, 16.8, 76.0, 18, 15, 4, "rising"),
            },
        }
        for uname, sub_map in mastery_matrix.items():
            stu = users[uname]
            for code, vals in sub_map.items():
                m, eng, acc, rt, col, att, cor, st, tr = vals
                StudentMastery.objects.get_or_create(
                    student=stu,
                    subject=subjects[code],
                    defaults={
                        "mastery_score": m,
                        "engagement_score": eng,
                        "accuracy_rate": acc,
                        "avg_response_seconds": rt,
                        "collaboration_score": col,
                        "attempts_count": att,
                        "correct_count": cor,
                        "streak_count": st,
                        "hints_used": max(0, att - cor - 1),
                        "trend": tr,
                    },
                )

        # 4. Seed Peer Collaboration Pods & Messages
        if CollaborationPod.objects.count() == 0:
            pod1 = CollaborationPod.objects.create(
                name="Pod Alpha · QMIX Builders",
                subject=subjects["MARL"],
                topic_focus="Credit Assignment & Monotonic Mixing",
                coordinator_note="Coordinator paired Ananya (mentor, 84%) with Aarav (58%) and Rohan (42%) for balanced peer scaffolding.",
                synergy_score=81.5,
            )
            PodMembership.objects.create(pod=pod1, student=users["ananya"], pod_role="mentor", contributions=6)
            PodMembership.objects.create(pod=pod1, student=users["aarav"], pod_role="peer", contributions=4)
            PodMembership.objects.create(pod=pod1, student=users["rohan"], pod_role="explorer", contributions=3)
            PodMessage.objects.bulk_create([
                PodMessage(pod=pod1, sender=users["ananya"], sender_label="Ananya Iyer", content="Key intuition: QMIX enforces non-negative weights so every agent's greedy choice helps the team total Q_tot."),
                PodMessage(pod=pod1, sender=users["aarav"], sender_label="Aarav Sharma", content="That helps! So the Tutor and Coordinator never work against each other when computing rewards."),
                PodMessage(pod=pod1, sender=None, sender_label="Tutor Agent", is_agent_tip=True, content="Bonus challenge: How does changing γ from 0.5 to 0.9 alter whether the Tutor picks Peer Pod over Easy Review?"),
            ])

            pod2 = CollaborationPod.objects.create(
                name="Pod Beta · Schema & Indexing Guild",
                subject=subjects["DBMS"],
                topic_focus="3NF Normalization & MySQL B-Tree Indexes",
                coordinator_note="Targeted support pod created because DBMS average variance crossed the fairness threshold.",
                synergy_score=74.0,
            )
            PodMembership.objects.create(pod=pod2, student=users["diya"], pod_role="mentor", contributions=5)
            PodMembership.objects.create(pod=pod2, student=users["aarav"], pod_role="explorer", contributions=2)
            PodMembership.objects.create(pod=pod2, student=users["ananya"], pod_role="peer", contributions=3)
            PodMessage.objects.bulk_create([
                PodMessage(pod=pod2, sender=users["diya"], sender_label="Diya Patel", content="Always put the most selective column first in composite indexes like (state_key, action)."),
                PodMessage(pod=pod2, sender=None, sender_label="Tutor Agent", is_agent_tip=True, content="Coordinator tip: Wrapping quiz submission + Q-table write in atomic() prevents drift."),
            ])

        # 5. Seed Historical Evaluation Records & Interaction Logs for rich initial charts
        if EvaluationRecord.objects.count() == 0:
            now = timezone.now()
            rng = random.Random(42)
            aarav = users["aarav"]
            history = [
                (10, "ML", 60, 1.4, "Solid grasp of gradient descent basics; watch step size intuition."),
                (8, "DSA", 80, 2.5, "Strong hash map lookup efficiency; ready for DAG scheduling."),
                (6, "MARL", 50, 0.7, "Explored MDP transitions; Tutor recommends a worked example."),
                (5, "DBMS", 40, -0.3, "Missed composite index trade-off; assigned peer review pod."),
                (4, "ML", 78, 2.2, "Applied bias-variance diagnostics accurately under time pressure."),
                (3, "MARL", 70, 1.9, "Good TD error reasoning; keep practicing ε-greedy decay."),
                (2, "DSA", 92, 3.1, "Excellent DP optimal substructure connection to Bellman backups."),
                (1, "ML", 86, 2.8, "Strong improvement in regularization & calibration concepts."),
            ]
            for days_ago, code, score, reward, fb in history:
                subj = subjects[code]
                mod = subj.modules.first()
                ts = now - timedelta(days=days_ago)
                EvaluationRecord.objects.create(
                    student=aarav,
                    subject=subj,
                    module=mod,
                    score_pct=score,
                    reward_earned=reward,
                    feedback_text=fb,
                    strengths="Consistent pacing & focus",
                    weak_areas="" if score >= 70 else f"{subj.title} fundamentals",
                    recommended_action="assign_hard_challenge" if score >= 82 else ("assign_medium_practice" if score >= 62 else "trigger_peer_session"),
                    created_at=ts,
                )
                InteractionLog.objects.create(
                    student=aarav,
                    subject=subj,
                    module=mod,
                    interaction_type="quiz_answer",
                    difficulty="medium" if score >= 60 else "easy",
                    is_correct=score >= 60,
                    response_time_seconds=round(rng.uniform(14, 28), 1),
                    used_hint=score < 60,
                    normalized_features={"knowledge_norm": round(score / 100, 2), "engagement_norm": 0.8},
                    created_at=ts,
                )

        # 6. Pre-train initial MARL Q-table with 28 cooperative episodes if empty
        if MARLQTable.objects.count() < 12:
            run_marl_simulation(episodes=28)

        # 7. Ensure rich initial AgentMessage log exists
        if AgentMessage.objects.count() < 4:
            AgentMessage.objects.bulk_create([
                AgentMessage(student=users["aarav"], subject=subjects["DBMS"], source_agent="evaluator", target_agent="tutor", message_type="alert", payload_summary="Detected dropping mastery trend in DBMS (46%). Suggesting Peer Pod + Worked Example.", metric_value=46.0),
                AgentMessage(student=users["aarav"], subject=subjects["MARL"], source_agent="tutor", target_agent="coordinator", message_type="policy_update", payload_summary="Raised Q-value for Applied Practice in MARL|developing|high|rising.", metric_value=1.42),
                AgentMessage(student=users["diya"], subject=subjects["ML"], source_agent="coordinator", target_agent="student", message_type="mentoring", payload_summary="Assigned Diya Patel as mentor role in Pod Beta for classroom fairness optimization.", metric_value=0.91),
            ])

        self.stdout.write(self.style.SUCCESS(
            f"Seed complete: {User.objects.count()} users, {Subject.objects.count()} subjects, "
            f"{LearningModule.objects.count()} modules, {QuizQuestion.objects.count()} questions, "
            f"{MARLQTable.objects.count()} Q-table cells, {RLTransition.objects.count()} RL transitions."
        ))
