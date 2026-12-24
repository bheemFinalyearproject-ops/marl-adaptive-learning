-- Production MySQL 8.0 Schema for AI-Based Personalized Learning System (MARL)
-- Engine: InnoDB | Charset: utf8mb4 | Mirrors learning/models.py

CREATE DATABASE IF NOT EXISTS marl_learning
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
USE marl_learning;

CREATE TABLE IF NOT EXISTS marl_users (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  password VARCHAR(128) NOT NULL,
  last_login DATETIME(6) NULL,
  is_superuser TINYINT(1) NOT NULL DEFAULT 0,
  username VARCHAR(150) NOT NULL UNIQUE,
  first_name VARCHAR(150) NOT NULL DEFAULT '',
  last_name VARCHAR(150) NOT NULL DEFAULT '',
  email VARCHAR(254) NOT NULL DEFAULT '',
  is_staff TINYINT(1) NOT NULL DEFAULT 0,
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  date_joined DATETIME(6) NOT NULL,
  role VARCHAR(16) NOT NULL DEFAULT 'student',
  department VARCHAR(100) NOT NULL DEFAULT 'Computer Science & AI',
  semester VARCHAR(40) NOT NULL DEFAULT 'Semester 6',
  learning_style VARCHAR(20) NOT NULL DEFAULT 'practice',
  target_mastery SMALLINT UNSIGNED NOT NULL DEFAULT 85,
  xp_points INT UNSIGNED NOT NULL DEFAULT 0,
  streak_days SMALLINT UNSIGNED NOT NULL DEFAULT 1,
  avatar_color VARCHAR(16) NOT NULL DEFAULT '#0F766E',
  bio VARCHAR(280) NOT NULL DEFAULT '',
  last_active_date DATE NOT NULL,
  INDEX idx_users_role (role)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS marl_subjects (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  code VARCHAR(16) NOT NULL UNIQUE,
  title VARCHAR(120) NOT NULL,
  description TEXT NOT NULL,
  accent_color VARCHAR(16) NOT NULL DEFAULT '#0F766E',
  `order` SMALLINT UNSIGNED NOT NULL DEFAULT 1
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS marl_learning_modules (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  subject_id BIGINT NOT NULL,
  title VARCHAR(150) NOT NULL,
  difficulty VARCHAR(12) NOT NULL DEFAULT 'medium',
  duration_minutes SMALLINT UNSIGNED NOT NULL DEFAULT 15,
  summary TEXT NOT NULL,
  key_concepts JSON NOT NULL,
  worked_example TEXT NOT NULL,
  `order` SMALLINT UNSIGNED NOT NULL DEFAULT 1,
  INDEX idx_modules_diff (difficulty),
  FOREIGN KEY (subject_id) REFERENCES marl_subjects(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS marl_quiz_questions (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  subject_id BIGINT NOT NULL,
  module_id BIGINT NOT NULL,
  difficulty VARCHAR(12) NOT NULL DEFAULT 'medium',
  prompt TEXT NOT NULL,
  options JSON NOT NULL,
  correct_index SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  explanation TEXT NOT NULL,
  hint_text VARCHAR(255) NOT NULL DEFAULT '',
  points SMALLINT UNSIGNED NOT NULL DEFAULT 20,
  INDEX idx_questions_diff (difficulty),
  FOREIGN KEY (subject_id) REFERENCES marl_subjects(id) ON DELETE CASCADE,
  FOREIGN KEY (module_id) REFERENCES marl_learning_modules(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS marl_student_mastery (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  student_id BIGINT NOT NULL,
  subject_id BIGINT NOT NULL,
  mastery_score DOUBLE NOT NULL DEFAULT 42.0,
  engagement_score DOUBLE NOT NULL DEFAULT 68.0,
  accuracy_rate DOUBLE NOT NULL DEFAULT 50.0,
  avg_response_seconds DOUBLE NOT NULL DEFAULT 24.0,
  collaboration_score DOUBLE NOT NULL DEFAULT 55.0,
  attempts_count INT UNSIGNED NOT NULL DEFAULT 0,
  correct_count INT UNSIGNED NOT NULL DEFAULT 0,
  streak_count SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  hints_used INT UNSIGNED NOT NULL DEFAULT 0,
  trend VARCHAR(12) NOT NULL DEFAULT 'steady',
  last_updated DATETIME(6) NOT NULL,
  UNIQUE KEY uq_student_subject (student_id, subject_id),
  FOREIGN KEY (student_id) REFERENCES marl_users(id) ON DELETE CASCADE,
  FOREIGN KEY (subject_id) REFERENCES marl_subjects(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS marl_interaction_logs (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  student_id BIGINT NOT NULL,
  subject_id BIGINT NOT NULL,
  module_id BIGINT NULL,
  question_id BIGINT NULL,
  interaction_type VARCHAR(32) NOT NULL DEFAULT 'quiz_answer',
  difficulty VARCHAR(12) NOT NULL DEFAULT 'medium',
  selected_index SMALLINT NULL,
  is_correct TINYINT(1) NOT NULL DEFAULT 0,
  response_time_seconds DOUBLE NOT NULL DEFAULT 20.0,
  used_hint TINYINT(1) NOT NULL DEFAULT 0,
  normalized_features JSON NOT NULL,
  created_at DATETIME(6) NOT NULL,
  INDEX idx_inter_type (interaction_type),
  INDEX idx_inter_created (created_at),
  FOREIGN KEY (student_id) REFERENCES marl_users(id) ON DELETE CASCADE,
  FOREIGN KEY (subject_id) REFERENCES marl_subjects(id) ON DELETE CASCADE,
  FOREIGN KEY (module_id) REFERENCES marl_learning_modules(id) ON DELETE SET NULL,
  FOREIGN KEY (question_id) REFERENCES marl_quiz_questions(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS marl_q_table (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  state_key VARCHAR(100) NOT NULL,
  action VARCHAR(40) NOT NULL,
  agent_role VARCHAR(24) NOT NULL DEFAULT 'tutor',
  q_value DOUBLE NOT NULL DEFAULT 0.0,
  visit_count INT UNSIGNED NOT NULL DEFAULT 0,
  updated_at DATETIME(6) NOT NULL,
  UNIQUE KEY uq_state_action_role (state_key, action, agent_role)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS marl_rl_transitions (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  student_id BIGINT NULL,
  subject_id BIGINT NULL,
  episode_number INT UNSIGNED NOT NULL DEFAULT 1,
  state_key VARCHAR(100) NOT NULL,
  action VARCHAR(40) NOT NULL,
  reward DOUBLE NOT NULL DEFAULT 0.0,
  reward_breakdown JSON NOT NULL,
  next_state_key VARCHAR(100) NOT NULL,
  q_before DOUBLE NOT NULL DEFAULT 0.0,
  q_after DOUBLE NOT NULL DEFAULT 0.0,
  td_error DOUBLE NOT NULL DEFAULT 0.0,
  epsilon DOUBLE NOT NULL DEFAULT 0.18,
  q_total_mix DOUBLE NOT NULL DEFAULT 0.0,
  algorithm VARCHAR(24) NOT NULL DEFAULT 'QMIX-MARL',
  is_simulation TINYINT(1) NOT NULL DEFAULT 0,
  rationale TEXT NOT NULL,
  created_at DATETIME(6) NOT NULL,
  INDEX idx_rl_ep (episode_number),
  INDEX idx_rl_sim (is_simulation),
  FOREIGN KEY (student_id) REFERENCES marl_users(id) ON DELETE SET NULL,
  FOREIGN KEY (subject_id) REFERENCES marl_subjects(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS marl_evaluation_records (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  student_id BIGINT NOT NULL,
  subject_id BIGINT NOT NULL,
  module_id BIGINT NULL,
  score_pct DOUBLE NOT NULL DEFAULT 0.0,
  reward_earned DOUBLE NOT NULL DEFAULT 0.0,
  feedback_text TEXT NOT NULL,
  strengths VARCHAR(240) NOT NULL DEFAULT '',
  weak_areas VARCHAR(240) NOT NULL DEFAULT '',
  recommended_action VARCHAR(40) NOT NULL DEFAULT 'assign_medium_practice',
  created_at DATETIME(6) NOT NULL,
  FOREIGN KEY (student_id) REFERENCES marl_users(id) ON DELETE CASCADE,
  FOREIGN KEY (subject_id) REFERENCES marl_subjects(id) ON DELETE CASCADE,
  FOREIGN KEY (module_id) REFERENCES marl_learning_modules(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS marl_collaboration_pods (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(120) NOT NULL,
  subject_id BIGINT NOT NULL,
  topic_focus VARCHAR(180) NOT NULL,
  coordinator_note TEXT NOT NULL,
  synergy_score DOUBLE NOT NULL DEFAULT 74.0,
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  created_at DATETIME(6) NOT NULL,
  FOREIGN KEY (subject_id) REFERENCES marl_subjects(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS marl_pod_memberships (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  pod_id BIGINT NOT NULL,
  student_id BIGINT NOT NULL,
  pod_role VARCHAR(24) NOT NULL DEFAULT 'peer',
  contributions INT UNSIGNED NOT NULL DEFAULT 0,
  joined_at DATETIME(6) NOT NULL,
  UNIQUE KEY uq_pod_student (pod_id, student_id),
  FOREIGN KEY (pod_id) REFERENCES marl_collaboration_pods(id) ON DELETE CASCADE,
  FOREIGN KEY (student_id) REFERENCES marl_users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS marl_pod_messages (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  pod_id BIGINT NOT NULL,
  sender_id BIGINT NULL,
  sender_label VARCHAR(80) NOT NULL,
  is_agent_tip TINYINT(1) NOT NULL DEFAULT 0,
  content TEXT NOT NULL,
  created_at DATETIME(6) NOT NULL,
  FOREIGN KEY (pod_id) REFERENCES marl_collaboration_pods(id) ON DELETE CASCADE,
  FOREIGN KEY (sender_id) REFERENCES marl_users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS marl_agent_messages (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  student_id BIGINT NULL,
  subject_id BIGINT NULL,
  source_agent VARCHAR(16) NOT NULL,
  target_agent VARCHAR(16) NOT NULL,
  message_type VARCHAR(32) NOT NULL DEFAULT 'policy_update',
  payload_summary TEXT NOT NULL,
  metric_value DOUBLE NULL,
  created_at DATETIME(6) NOT NULL,
  INDEX idx_agent_msg_time (created_at),
  FOREIGN KEY (student_id) REFERENCES marl_users(id) ON DELETE SET NULL,
  FOREIGN KEY (subject_id) REFERENCES marl_subjects(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS marl_system_config (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  `key` VARCHAR(32) NOT NULL UNIQUE DEFAULT 'global',
  active_algorithm VARCHAR(24) NOT NULL DEFAULT 'QMIX-MARL',
  learning_rate_alpha DOUBLE NOT NULL DEFAULT 0.25,
  discount_factor_gamma DOUBLE NOT NULL DEFAULT 0.90,
  exploration_epsilon DOUBLE NOT NULL DEFAULT 0.18,
  epsilon_min DOUBLE NOT NULL DEFAULT 0.05,
  epsilon_decay DOUBLE NOT NULL DEFAULT 0.992,
  collab_bonus DOUBLE NOT NULL DEFAULT 0.80,
  fairness_weight DOUBLE NOT NULL DEFAULT 0.35,
  current_episode INT UNSIGNED NOT NULL DEFAULT 1,
  updated_at DATETIME(6) NOT NULL
) ENGINE=InnoDB;
