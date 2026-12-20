export type CommunicationMode = "text" | "voice" | "video";
export type FeedbackMode = "simulation" | "practice";
export type SessionStatus = "CREATED" | "IN_PROGRESS" | "PAUSED" | "COMPLETED" | "CANCELLED";

export interface CodingSpec {
  problem_statement: string;
  input_output_spec: string;
  constraints: string[];
  example_test_cases: Array<{
    input: string;
    output: string;
    explanation?: string | null;
  }>;
  edge_cases: string[];
  expected_concepts: string[];
}

export interface CandidateQuestion {
  id: string;
  order_index: number;
  question_text: string;
  category: string;
  subcategory: string;
  difficulty: string;
  question_type: string;
  related_skill?: string | null;
  related_concept?: string | null;
  estimated_time_minutes: number;
  is_followup?: boolean;
  followup_type?: string | null;
  parent_question_id?: string | null;
  coding_spec?: CodingSpec | null;
}

export interface InterviewSession {
  id: string;
  candidate_session_id?: string | null;
  question_set_id: string;
  resume_id: string;
  jd_analysis_id?: string | null;
  target_role: string;
  category: string;
  difficulty: string;
  communication_mode: CommunicationMode;
  status: SessionStatus;
  current_question_position: number;
  total_questions: number;
  duration_minutes: number;
  started_at?: string | null;
  ended_at?: string | null;
  created_at: string;
}

export interface InterviewMessage {
  id: string;
  session_id: string;
  question_id?: string | null;
  role: "interviewer" | "candidate" | "system";
  content: string;
  turn_number: number;
  created_at: string;
}

export interface InterviewProgress {
  session_id: string;
  status: SessionStatus;
  current_question_position: number;
  total_questions: number;
  answered_questions: number;
  remaining_questions: number;
  completion_percentage: number;
  duration_minutes: number;
  total_followups_asked: number;
  elapsed_seconds: number;
  remaining_seconds: number;
  is_time_expired: boolean;
}

export interface InterviewTurnResponse {
  session: InterviewSession;
  interviewer_utterance: {
    text: string;
    utterance_type: string;
    question_id?: string | null;
  };
  active_question?: CandidateQuestion | null;
  progress: InterviewProgress;
  evaluation?: EvaluationItem | null;
}

export interface EvaluationItem {
  id: string;
  answer_id: string;
  question_id: string;
  overall_score: number | null;
  dimension_scores?: Record<string, number> | null;
  feedback?: {
    short_summary?: string;
    strengths?: string[];
    incorrect_statements?: string[];
    missing_concepts?: string[];
    improvement_suggestions?: string[];
  } | null;
  evaluation_confidence: string;
  evaluation_status: string;
}

export interface InterviewReport {
  session_id: string;
  target_role: string;
  category: string;
  difficulty: string;
  status: SessionStatus;
  overall_score?: number | null;
  total_questions: number;
  answered_questions: number;
  evaluation_summary?: string | null;
  strengths?: string[];
  improvement_areas?: string[];
  question_breakdown?: Array<{
    question_text: string;
    answer_text?: string | null;
    score?: number | null;
    feedback_summary?: string | null;
  }>;
}
