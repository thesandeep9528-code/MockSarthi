import { useEffect, useState } from "react";
import { Briefcase, Loader2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch, getCandidateSessionId } from "@/lib/api";

interface ResumeSummary {
  id: string;
  original_filename: string;
  processing_status: string;
}

interface JDSummary {
  id: string;
  resume_id: string;
  company_name: string;
  job_title: string;
  match_score: number | null;
  processing_status: string;
}

interface JDDetail extends JDSummary {
  extracted_jd_profile?: {
    required_skills?: Record<string, string[]>;
    preferred_skills?: Record<string, string[]>;
    responsibilities?: {
      main_responsibilities?: string[];
    };
  };
  scoring_breakdown?: {
    required_skills_score: number;
    preferred_skills_score: number;
    project_relevance_score: number;
    experience_alignment_score: number;
    education_qualifications_score: number;
    total_score: number;
    methodology_note: string;
  };
  matched_requirements?: Array<{
    requirement: string;
    match_status: string;
    evidence_detail: string;
  }>;
  missing_or_weak_requirements?: Array<{
    requirement: string;
    match_status: string;
    evidence_detail: string;
  }>;
  project_relevance?: Array<{
    project_name: string;
    relevance_level: string;
    reasoning: string;
  }>;
  preparation_report?: {
    strong_matching_areas?: string[];
    missing_or_weak_skills?: string[];
    recommended_priorities?: string[];
    study_roadmap?: string[];
  };
}

export function JDAnalysisPage() {
  const sessionId = getCandidateSessionId();
  const [resumes, setResumes] = useState<ResumeSummary[]>([]);
  const [jds, setJds] = useState<JDSummary[]>([]);
  const [selectedResumeId, setSelectedResumeId] = useState("");
  const [selectedJdId, setSelectedJdId] = useState("");
  const [activeJd, setActiveJd] = useState<JDDetail | null>(null);

  const [companyName, setCompanyName] = useState("");
  const [jobTitle, setJobTitle] = useState("");
  const [rawJdText, setRawJdText] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadInitial = async (selectJd?: string) => {
    try {
      const [resList, jdList] = await Promise.all([
        apiFetch<ResumeSummary[]>("/api/v1/resumes?limit=25"),
        apiFetch<JDSummary[]>("/api/v1/jds?limit=25"),
      ]);
      const readyRes = resList.filter((r) => r.processing_status === "completed");
      setResumes(readyRes);
      if (readyRes.length > 0 && !selectedResumeId) {
        setSelectedResumeId(readyRes[0].id);
      }
      setJds(jdList);
      const targetJd = selectJd || (jdList[0]?.id ?? "");
      if (targetJd) {
        setSelectedJdId(targetJd);
        const detail = await apiFetch<JDDetail>(`/api/v1/jds/${targetJd}`);
        setActiveJd(detail);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load JD data.");
    }
  };

  useEffect(() => {
    loadInitial();
  }, []);

  const handleSelectJd = async (id: string) => {
    setSelectedJdId(id);
    setError(null);
    try {
      const detail = await apiFetch<JDDetail>(`/api/v1/jds/${id}`);
      setActiveJd(detail);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load JD details.");
    }
  };

  const handleAnalyze = async () => {
    if (!selectedResumeId) {
      setError("Please upload and analyze a resume first.");
      return;
    }
    if (!companyName.trim() || !jobTitle.trim() || rawJdText.trim().length < 60) {
      setError("Provide company name, job title, and a job description (at least 60 characters).");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const result = await apiFetch<JDDetail>("/api/v1/jds/analyze", {
        method: "POST",
        body: JSON.stringify({
          resume_id: selectedResumeId,
          company_name: companyName.trim(),
          job_title: jobTitle.trim(),
          raw_jd_text: rawJdText.trim(),
          session_id: sessionId,
        }),
      });
      setActiveJd(result);
      await loadInitial(result.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "JD analysis failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Analyze Job Description</CardTitle>
            <CardDescription>
              Hybrid matching combines exact skills, OpenAI embeddings cosine similarity, and LLM evidence reasoning.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-[#64748B]">Saved Resume</label>
                <select
                  value={selectedResumeId}
                  onChange={(e) => setSelectedResumeId(e.target.value)}
                  className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
                >
                  {resumes.length === 0 && <option value="">No analyzed resume</option>}
                  {resumes.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.original_filename}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#64748B]">Company Name</label>
                <input
                  value={companyName}
                  onChange={(e) => setCompanyName(e.target.value)}
                  placeholder="e.g., Acme AI"
                  className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#64748B]">Job Title</label>
                <input
                  value={jobTitle}
                  onChange={(e) => setJobTitle(e.target.value)}
                  placeholder="e.g., GenAI Intern"
                  className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-[#64748B]">
                Job Description Text
              </label>
              <textarea
                rows={5}
                value={rawJdText}
                onChange={(e) => setRawJdText(e.target.value)}
                placeholder="Paste the complete job description here..."
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
              />
            </div>

            {error && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
                {error}
              </div>
            )}

            <Button variant="primary" onClick={handleAnalyze} disabled={submitting}>
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Analyzing JD & Matching...
                </>
              ) : (
                <>
                  <Briefcase className="h-4 w-4" />
                  Analyze & Match JD
                </>
              )}
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Saved JD Analyses</CardTitle>
            <CardDescription>{jds.length} saved</CardDescription>
          </CardHeader>
          <CardContent>
            {jds.length > 0 ? (
              <select
                value={selectedJdId}
                onChange={(e) => handleSelectJd(e.target.value)}
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
              >
                {jds.map((j) => (
                  <option key={j.id} value={j.id}>
                    {j.company_name} — {j.job_title} (
                    {j.match_score != null ? `${j.match_score.toFixed(0)}/100` : j.processing_status})
                  </option>
                ))}
              </select>
            ) : (
              <p className="text-xs text-[#64748B]">No JD analyses saved yet.</p>
            )}
          </CardContent>
        </Card>
      </div>

      {activeJd && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>
                Job Fit Score — {activeJd.company_name} ({activeJd.job_title})
              </CardTitle>
              <CardDescription>
                Weighted internal fit score (not a hiring guarantee)
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="flex items-baseline gap-2">
                <span className="text-3xl font-bold text-[#111827]">
                  {activeJd.match_score != null ? activeJd.match_score.toFixed(1) : "N/A"}
                </span>
                <span className="text-sm text-[#64748B]">/ 100</span>
              </div>

              {activeJd.scoring_breakdown && (
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5">
                    Required Skills: <strong>{activeJd.scoring_breakdown.required_skills_score.toFixed(0)}</strong>
                  </div>
                  <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5">
                    Preferred Skills: <strong>{activeJd.scoring_breakdown.preferred_skills_score.toFixed(0)}</strong>
                  </div>
                  <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5">
                    Project Relevance: <strong>{activeJd.scoring_breakdown.project_relevance_score.toFixed(0)}</strong>
                  </div>
                  <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5">
                    Experience / Edu:{" "}
                    <strong>
                      {activeJd.scoring_breakdown.experience_alignment_score.toFixed(0)} /{" "}
                      {activeJd.scoring_breakdown.education_qualifications_score.toFixed(0)}
                    </strong>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Matched vs. Missing Skills</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4 text-xs">
              <div>
                <p className="mb-1.5 font-semibold text-[#0F172A]">Demonstrated / Matched</p>
                {activeJd.matched_requirements?.length ? (
                  <div className="flex flex-wrap gap-1.5">
                    {activeJd.matched_requirements.map((m, i) => (
                      <Badge key={i} variant="teal">
                        {m.requirement}
                      </Badge>
                    ))}
                  </div>
                ) : (
                  <p className="text-[#64748B]">None matched directly.</p>
                )}
              </div>
              <div>
                <p className="mb-1.5 font-semibold text-[#0F172A]">Missing or Weakly Evidenced</p>
                {activeJd.missing_or_weak_requirements?.length ? (
                  <div className="flex flex-wrap gap-1.5">
                    {activeJd.missing_or_weak_requirements.map((m, i) => (
                      <Badge key={i} variant="warning">
                        {m.requirement}
                      </Badge>
                    ))}
                  </div>
                ) : (
                  <p className="text-[#64748B]">No gaps identified.</p>
                )}
              </div>
            </CardContent>
          </Card>

          {activeJd.preparation_report && (
            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle>Role-Specific Preparation Recommendations</CardTitle>
              </CardHeader>
              <CardContent className="grid gap-4 md:grid-cols-2 text-xs">
                <div>
                  <p className="mb-1.5 font-semibold text-[#0F172A]">Recommended Priorities</p>
                  <ul className="list-disc space-y-1 pl-4 text-[#64748B]">
                    {(activeJd.preparation_report.recommended_priorities || []).map((p, i) => (
                      <li key={i}>{p}</li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="mb-1.5 font-semibold text-[#0F172A]">Suggested Study Roadmap</p>
                  <ul className="list-disc space-y-1 pl-4 text-[#64748B]">
                    {(activeJd.preparation_report.study_roadmap || []).map((s, i) => (
                      <li key={i}>{s}</li>
                    ))}
                  </ul>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
