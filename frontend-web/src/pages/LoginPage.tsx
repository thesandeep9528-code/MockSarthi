import { useState } from "react";
import { KeyRound, Loader2, LogIn, Sparkles, UserPlus } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch, saveAuthSession, type AuthUser } from "@/lib/api";

interface AuthResp {
  access_token: string;
  token_type: string;
  user: AuthUser;
}

const DEMO_EMAIL = "demo@mocksarthi.ai";
const DEMO_PASS = "Demo@1234";

export function LoginPage() {
  const navigate = useNavigate();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleAutofillDemo = () => {
    setMode("login");
    setEmail(DEMO_EMAIL);
    setPassword(DEMO_PASS);
    setError(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const endpoint = mode === "login" ? "/api/v1/auth/login" : "/api/v1/auth/register";
      const payload =
        mode === "login"
          ? { email: email.trim(), password }
          : { full_name: fullName.trim(), email: email.trim(), password };
      const res = await apiFetch<AuthResp>(endpoint, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      saveAuthSession(res.access_token, res.user);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F8FAFC] p-4">
      <div className="w-full max-w-md space-y-5">
        <div className="text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-gradient-to-br from-[#6366F1] to-[#14B8A6] text-base font-bold text-white shadow-sm">
            MS
          </div>
          <h1 className="text-2xl font-bold text-[#0F172A]">MockSarthi</h1>
          <p className="mt-1 text-sm text-[#64748B]">
            Your AI Interview Companion — Sign in to continue
          </p>
        </div>

        <Card>
          <CardHeader className="pb-3">
            <div className="flex items-center justify-between gap-2">
              <CardTitle>{mode === "login" ? "Sign In" : "Create Account"}</CardTitle>
              <div className="inline-flex rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => {
                    setMode("login");
                    setError(null);
                  }}
                  className={`rounded-md px-2.5 py-1 font-medium cursor-pointer ${
                    mode === "login" ? "bg-[#111827] text-white" : "text-[#64748B]"
                  }`}
                >
                  Login
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setMode("register");
                    setError(null);
                  }}
                  className={`rounded-md px-2.5 py-1 font-medium cursor-pointer ${
                    mode === "register" ? "bg-[#111827] text-white" : "text-[#64748B]"
                  }`}
                >
                  Register
                </button>
              </div>
            </div>
            <CardDescription>
              {mode === "login"
                ? "Access your resumes, interviews, recordings, and analytics."
                : "Create an isolated candidate workspace in PostgreSQL."}
            </CardDescription>
          </CardHeader>

          <CardContent className="space-y-4">
            {/* Demo Credentials Autofill Box */}
            <div className="rounded-xl border border-indigo-200 bg-indigo-50/60 p-3.5 text-xs">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 font-semibold text-[#111827]">
                  <Sparkles className="h-3.5 w-3.5 text-[#6366F1]" />
                  Demo Credentials
                </div>
                <Badge variant="indigo">Instant Access</Badge>
              </div>
              <p className="mt-1.5 text-[#64748B]">
                Email: <code className="font-mono text-[#0F172A]">{DEMO_EMAIL}</code> · Password:{" "}
                <code className="font-mono text-[#0F172A]">{DEMO_PASS}</code>
              </p>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleAutofillDemo}
                className="mt-2.5 w-full border-indigo-300 bg-white text-[#6366F1] hover:bg-indigo-50"
              >
                <KeyRound className="h-3.5 w-3.5" />
                Fill Demo Credentials
              </Button>
            </div>

            <form onSubmit={handleSubmit} className="space-y-3">
              {mode === "register" && (
                <div>
                  <label className="mb-1 block text-xs font-medium text-[#64748B]">
                    Full Name
                  </label>
                  <input
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="e.g., Sandeep Kumar"
                    className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm focus:border-[#6366F1] focus:outline-none"
                  />
                </div>
              )}

              <div>
                <label className="mb-1 block text-xs font-medium text-[#64748B]">
                  Email Address
                </label>
                <input
                  required
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm focus:border-[#6366F1] focus:outline-none"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-[#64748B]">
                  Password
                </label>
                <input
                  required
                  type="password"
                  minLength={6}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm focus:border-[#6366F1] focus:outline-none"
                />
              </div>

              {error && (
                <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                  {error}
                </div>
              )}

              <Button type="submit" variant="primary" className="w-full" disabled={busy}>
                {busy ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    {mode === "login" ? "Signing in..." : "Creating account..."}
                  </>
                ) : mode === "login" ? (
                  <>
                    <LogIn className="h-4 w-4" />
                    Sign In
                  </>
                ) : (
                  <>
                    <UserPlus className="h-4 w-4" />
                    Create Account
                  </>
                )}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
