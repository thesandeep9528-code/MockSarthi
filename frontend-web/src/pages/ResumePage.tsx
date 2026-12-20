import { useEffect, useState } from "react";
import { FileUp, Loader2, RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch, getCandidateSessionId } from "@/lib/api";

interface ResumeSummary {
  id: string;
  original_filename: string;
  file_size_bytes: number;
  page_count: number;
  processing_status: string;
  created_at: string;
}

interface CandidateProfile {
  personal_information?: {
    full_name?: string | null;
    email?: string | null;
    phone_number?: string | null;
    location?: string | null;
    linkedin_url?: string | null;
    github_url?: string | null;
    portfolio_url?: string | null;
  };
  education?: Array<{
    degree?: string | null;
    institution?: string | null;
    graduation_year?: string | null;
    cgpa_or_percentage?: string | null;
  }>;
  skills?: Record<string, string[]>;
  projects?: Array<{
    project_name: string;
    description?: string | null;
    technologies_used?: string[];
    key_features?: string[];
    stated_contribution?: string | null;
    challenges_or_achievements?: string | null;
  }>;
  experience?: Array<{
    company_name?: string | null;
    role?: string | null;
    duration?: string | null;
    responsibilities?: string[];
    employment_details?: string | null;
  }>;
  additional_information?: {
    certifications?: string[];
    achievements?: string[];
    extracurricular_activities?: string[];
  };
  extraction_notes?: string[];
}

interface ResumeDetail extends ResumeSummary {
  error_message?: string | null;
  reused_cached_analysis?: boolean;
  structured_profile?: CandidateProfile | null;
}

export function ResumePage() {
  const sessionId = getCandidateSessionId();
  const [resumes, setResumes] = useState<ResumeSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [activeResume, setActiveResume] = useState<ResumeDetail | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [forceReanalyze, setForceReanalyze] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [loadingList, setLoadingList] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const loadList = async (selectId?: string) => {
    setLoadingList(true);
    try {
      const list = await apiFetch<ResumeSummary[]>("/api/v1/resumes?limit=25");
      setResumes(list);
      const target = selectId || (list[0]?.id ?? "");
      if (target) {
        setSelectedId(target);
        const detail = await apiFetch<ResumeDetail>(`/api/v1/resumes/${target}`);
        setActiveResume(detail);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load resumes.");
    } finally {
      setLoadingList(false);
    }
  };

  useEffect(() => {
    loadList();
  }, []);

  const handleSelectResume = async (id: string) => {
    setSelectedId(id);
    setError(null);
    try {
      const detail = await apiFetch<ResumeDetail>(`/api/v1/resumes/${id}`);
      setActiveResume(detail);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load resume details.");
    }
  };

  const handleUpload = async () => {
    if (!file) return;
    setUploading(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("session_id", sessionId);
      form.append("force_reanalyze", String(forceReanalyze));

      const uploaded = await apiFetch<ResumeDetail>("/api/v1/resumes/upload", {
        method: "POST",
        body: form,
      });
      setActiveResume(uploaded);
      setSuccessMsg(
        `Analyzed '${uploaded.original_filename}' (${uploaded.page_count} page(s), status: ${uploaded.processing_status}).`
      );
      setFile(null);
      await loadList(uploaded.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Resume upload failed.");
    } finally {
      setUploading(false);
    }
  };

  const profile = activeResume?.structured_profile;

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Upload PDF Resume</CardTitle>
            <CardDescription>
              Supports text-based PDFs and automatic OpenAI Vision OCR fallback for scanned/image PDFs.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
              <input
                type="file"
                accept=".pdf,application/pdf"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                className="block w-full rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 text-sm text-[#0F172A] file:mr-3 file:rounded-md file:border-0 file:bg-[#111827] file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-white"
              />
              <Button
                variant="primary"
                onClick={handleUpload}
                disabled={!file || uploading}
                className="shrink-0"
              >
                {uploading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Analyzing...
                  </>
                ) : (
                  <>
                    <FileUp className="h-4 w-4" />
                    Analyze Resume
                  </>
                )}
              </Button>
            </div>

            <label className="flex items-center gap-2 text-xs text-[#64748B]">
              <input
                type="checkbox"
                checked={forceReanalyze}
                onChange={(e) => setForceReanalyze(e.target.checked)}
                className="rounded border-[#E2E8F0]"
              />
              Force fresh AI analysis (skip duplicate SHA-256 cache)
            </label>

            {error && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
                {error}
              </div>
            )}
            {successMsg && (
              <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-700">
                {successMsg}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Saved Resumes</CardTitle>
              <CardDescription>{resumes.length} stored</CardDescription>
            </div>
            <Button variant="ghost" size="icon" onClick={() => loadList(selectedId)} disabled={loadingList}>
              <RefreshCw className={`h-4 w-4 ${loadingList ? "animate-spin" : ""}`} />
            </Button>
          </CardHeader>
          <CardContent>
            {resumes.length > 0 ? (
              <select
                value={selectedId}
                onChange={(e) => handleSelectResume(e.target.value)}
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm text-[#0F172A]"
              >
                {resumes.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.original_filename} ({r.processing_status})
                  </option>
                ))}
              </select>
            ) : (
              <p className="text-xs text-[#64748B]">No resumes uploaded yet.</p>
            )}
          </CardContent>
        </Card>
      </div>

      {profile && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Personal & Education</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4 text-sm">
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div>
                  <span className="text-[#64748B]">Name: </span>
                  <span className="font-medium">{profile.personal_information?.full_name || "N/A"}</span>
                </div>
                <div>
                  <span className="text-[#64748B]">Email: </span>
                  <span className="font-medium">{profile.personal_information?.email || "N/A"}</span>
                </div>
                <div>
                  <span className="text-[#64748B]">Location: </span>
                  <span className="font-medium">{profile.personal_information?.location || "N/A"}</span>
                </div>
                <div>
                  <span className="text-[#64748B]">GitHub: </span>
                  <span className="font-medium break-all">{profile.personal_information?.github_url || "N/A"}</span>
                </div>
              </div>

              <div>
                <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[#64748B]">
                  Education
                </p>
                {profile.education?.length ? (
                  <div className="space-y-2">
                    {profile.education.map((edu, i) => (
                      <div key={i} className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5 text-xs">
                        <p className="font-medium text-[#0F172A]">{edu.degree || "Degree"}</p>
                        <p className="text-[#64748B]">
                          {edu.institution || "Institution"} · {edu.graduation_year || "Year N/A"}
                          {edu.cgpa_or_percentage ? ` · ${edu.cgpa_or_percentage}` : ""}
                        </p>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-[#64748B]">No education entries extracted.</p>
                )}
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Extracted Skills</CardTitle>
              <CardDescription>Categorized technical & explicit soft skills</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {profile.skills ? (
                Object.entries(profile.skills).map(([group, items]) =>
                  items && items.length > 0 ? (
                    <div key={group}>
                      <p className="mb-1 text-xs font-medium capitalize text-[#64748B]">
                        {group.replace(/_/g, " ")}
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {items.map((skill) => (
                          <Badge key={`${group}-${skill}`} variant="indigo">
                            {skill}
                          </Badge>
                        ))}
                      </div>
                    </div>
                  ) : null
                )
              ) : (
                <p className="text-xs text-[#64748B]">No skills extracted.</p>
              )}
            </CardContent>
          </Card>

          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle>Projects ({profile.projects?.length ?? 0})</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-4 md:grid-cols-2">
              {profile.projects?.length ? (
                profile.projects.map((proj, idx) => (
                  <div key={idx} className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-4 text-sm">
                    <p className="font-semibold text-[#0F172A]">{proj.project_name}</p>
                    {proj.description && (
                      <p className="mt-1 text-xs text-[#64748B]">{proj.description}</p>
                    )}
                    {proj.technologies_used && proj.technologies_used.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {proj.technologies_used.map((tech) => (
                          <Badge key={tech} variant="teal">
                            {tech}
                          </Badge>
                        ))}
                      </div>
                    )}
                    {proj.stated_contribution && (
                      <p className="mt-2 text-xs text-[#0F172A]">
                        <span className="font-medium">Contribution:</span> {proj.stated_contribution}
                      </p>
                    )}
                  </div>
                ))
              ) : (
                <p className="text-xs text-[#64748B]">No projects extracted from this resume.</p>
              )}
            </CardContent>
          </Card>

          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle>Experience & Notes</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              {profile.experience?.length ? (
                <div className="space-y-3">
                  {profile.experience.map((exp, idx) => (
                    <div key={idx} className="rounded-lg border border-[#E2E8F0] p-3 text-xs">
                      <p className="font-semibold text-[#0F172A]">
                        {exp.role || "Role"} — {exp.company_name || "Company"} ({exp.duration || "Duration N/A"})
                      </p>
                      {exp.responsibilities && exp.responsibilities.length > 0 && (
                        <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-[#64748B]">
                          {exp.responsibilities.map((r, i) => (
                            <li key={i}>{r}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-[#64748B]">No work or internship experience entries found.</p>
              )}

              {profile.extraction_notes && profile.extraction_notes.length > 0 && (
                <div className="rounded-lg border border-indigo-200 bg-indigo-50 p-3 text-xs text-indigo-900">
                  <p className="font-semibold">Extraction Notes</p>
                  <ul className="mt-1 list-disc pl-4">
                    {profile.extraction_notes.map((n, i) => (
                      <li key={i}>{n}</li>
                    ))}
                  </ul>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
