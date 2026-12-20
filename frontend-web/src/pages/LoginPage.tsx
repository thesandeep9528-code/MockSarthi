import { useState } from "react";
import { Loader2 } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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
      <div className="w-full max-w-sm space-y-6">
        <div className="text-center">
          <img
            src="/mocksarthi-logo.jpg"
            alt="MockSarthi Logo"
            className="mx-auto mb-3 h-20 w-20 rounded-2xl object-cover shadow-sm"
          />
          <h1 className="text-2xl font-bold tracking-tight text-[#0F172A]">MockSarthi</h1>
          <p className="mt-1 text-sm text-[#64748B]">Your AI Interview Companion</p>
        </div>

        <Card className="shadow-sm">
          <CardContent className="space-y-4 p-6">
            <div className="grid grid-cols-2 rounded-lg bg-[#F1F5F9] p-1 text-xs font-medium">
              <button
                type="button"
                onClick={() => {
                  setMode("login");
                  setError(null);
                }}
                className={`rounded-md py-1.5 transition-colors cursor-pointer ${
                  mode === "login" ? "bg-white text-[#0F172A] shadow-xs" : "text-[#64748B]"
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode("register");
                  setError(null);
                }}
                className={`rounded-md py-1.5 transition-colors cursor-pointer ${
                  mode === "register" ? "bg-white text-[#0F172A] shadow-xs" : "text-[#64748B]"
                }`}
              >
                Create Account
              </button>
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
                    placeholder="Sandeep Kumar"
                    className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm focus:border-[#6366F1] focus:outline-none"
                  />
                </div>
              )}

              <div>
                <label className="mb-1 block text-xs font-medium text-[#64748B]">Email</label>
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
                <label className="mb-1 block text-xs font-medium text-[#64748B]">Password</label>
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
                    Please wait...
                  </>
                ) : mode === "login" ? (
                  "Sign In"
                ) : (
                  "Create Account"
                )}
              </Button>
            </form>

            <div className="border-t border-[#E2E8F0] pt-3 text-center">
              <button
                type="button"
                onClick={handleAutofillDemo}
                className="text-xs font-medium text-[#6366F1] hover:underline cursor-pointer"
              >
                Use Demo Credentials ({DEMO_EMAIL})
              </button>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
