# System Architecture & Database Design

## 1. End-to-End 7-Block Pipeline

```mermaid
flowchart LR
    B1["1. Data & User Management\n(MySQL / SQLite)"] --> B2["2. Preprocessing & Feature Eng.\n(preprocessing.py)"]
    B2 --> B3["3. Multi-Agent Environment\n(Student, Tutor, Evaluator, Coordinator)"]
    B3 --> B4["4. RL Engine\n(Q-Learning & QMIX Mixing)"]
    B4 --> B5["5. Evaluation & Reward\n(Multi-Objective Score)"]
    B3 <--> B5
    B5 --> B6["6. Analytics & Adaptation\n(Next-Best-Action)"]
    B6 --> B7["7. Reports & Dashboard\n(HTML5/CSS3/JS SPA)"]
    B6 -. "Feedback Loop" .-> B4
```

## 2. Database Entity-Relationship Diagram

```mermaid
erDiagram
    MARL_USERS ||--o{ MARL_STUDENT_MASTERY : tracks
    MARL_SUBJECTS ||--o{ MARL_STUDENT_MASTERY : measures
    MARL_SUBJECTS ||--o{ MARL_LEARNING_MODULES : contains
    MARL_LEARNING_MODULES ||--o{ MARL_QUIZ_QUESTIONS : includes
    MARL_USERS ||--o{ MARL_INTERACTION_LOGS : generates
    MARL_USERS ||--o{ MARL_EVALUATION_RECORDS : receives
    MARL_USERS ||--o{ MARL_RL_TRANSITIONS : triggers
    MARL_USERS ||--o{ MARL_POD_MEMBERSHIPS : joins
    MARL_COLLABORATION_PODS ||--o{ MARL_POD_MEMBERSHIPS : groups
    MARL_COLLABORATION_PODS ||--o{ MARL_POD_MESSAGES : hosts
```

## 3. REST API Endpoints

| Method | Endpoint | Access | Purpose |
| --- | --- | --- | --- |
| `GET` | `/health/` | Public | Readiness check for Docker / Render / Nginx |
| `GET` | `/api/dashboard/` | Authenticated | KPIs, subject mastery, Q-value recommendation, agent feed, badges |
| `GET` | `/api/subjects/` | Authenticated | Curriculum modules, worked examples, recommended actions |
| `GET` | `/api/quiz/next/` | Authenticated | Adaptive question picker (`subject`, `difficulty`, `module_id`) |
| `POST` | `/api/quiz/submit/` | Authenticated | Runs full MARL loop (preprocess → reward → Q-update → message bus) |
| `GET` | `/api/pods/` | Authenticated | Coordinator-assigned peer pods & message streams |
| `POST` | `/api/pods/<id>/message/` | Authenticated | Sends peer insight & grants cooperative MARL reward |
| `POST` | `/api/pods/rebalance/` | Authenticated | Coordinator rebalances pod pairings for classroom fairness |
| `GET` | `/api/marl/lab/` | Authenticated | Q-table heatmap matrix, reward curve, transition ledger |
| `POST` | `/api/marl/simulate/` | Authenticated | Runs N real multi-agent Q-learning episodes against DB |
| `GET` | `/api/reports/` | Authenticated | Subject analytics summary & evaluation history |
| `GET` | `/api/reports/export/` | Authenticated | Streams downloadable CSV report |
| `GET` | `/api/tutor/overview/` | Tutor / Admin | Roster, fairness index, intervention alerts |
| `GET` | `/api/admin/overview/` | Admin | System metrics, user list, hyperparameters |
| `POST` | `/api/admin/config/` | Admin | Live update of `α`, `γ`, `ε`, algorithm, fairness weight |
| `POST` | `/api/admin/users/<id>/role/` | Admin | Update user role or active flag |
| `POST` | `/api/profile/` | Authenticated | Update learning style, goal, bio |
