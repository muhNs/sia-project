import { useState } from "react";
import type { FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { Eye, EyeOff } from "lucide-react";
import { useAuth } from "../authContext";
import { errorMessage } from "../../../shared/api/http";

export function LoginPage() {
  const { signIn } = useAuth();
  const [email, setEmail] = useState("admin@example.com");
  const [password, setPassword] = useState("script-demo-123");
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const requested = location.state?.from;
  const target =
    typeof requested === "string" &&
    requested.startsWith("/") &&
    !requested.startsWith("//")
      ? requested
      : "/dashboard";

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await signIn(email, password);
      navigate(target, { replace: true });
    } catch (submitError) {
      setError(errorMessage(submitError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-dvh min-w-0 bg-white text-[#111936] lg:grid-cols-[42%_58%]">
      <div
        className="relative hidden min-h-dvh overflow-hidden bg-[#0b4fc7] bg-repeat lg:block"
        style={{
          backgroundImage: "url('/sia-batik-pattern.svg')",
          backgroundSize: "360px 360px",
        }}
        aria-hidden="true"
      >
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_18%_12%,rgba(56,189,248,0.26),transparent_34%),linear-gradient(145deg,rgba(29,78,216,0.18),rgba(3,37,116,0.42))]" />
      </div>

      <div className="grid min-h-dvh min-w-0 grid-cols-[minmax(0,1fr)] grid-rows-[auto_1fr]">
        <header className="px-6 pt-6 sm:px-10 sm:pt-8">
        <div className="inline-flex items-center gap-3">
          <div
            className="flex h-9 w-9 shrink-0 items-end gap-[3px]"
            aria-hidden="true"
          >
            <span className="h-3.5 w-2.5 rounded-t-sm bg-gradient-to-t from-sky-400 to-sky-500" />
            <span className="h-6 w-2.5 rounded-t-sm bg-gradient-to-t from-sky-400 to-blue-500" />
            <span className="h-8 w-2.5 rounded-t-sm bg-gradient-to-t from-sky-400 to-blue-600" />
          </div>
          <div>
            <p className="text-[23px] font-bold leading-6 tracking-tight text-[#10152f]">
              SIA
            </p>
            <p className="text-xs text-[#394364]">Sistem Akuntansi</p>
          </div>
        </div>
        </header>

        <section className="flex min-w-0 items-center justify-center px-6 pb-10 pt-8 sm:px-10 sm:pb-14">
          <div className="min-w-0 w-full max-w-[590px]">
          <div className="mb-14 text-center">
            <h1 className="text-balance text-3xl font-semibold tracking-tight text-[#3f3a50] sm:text-4xl">
              Login
            </h1>
            <p className="mt-3 text-pretty text-base text-[#5f5a70] sm:text-lg">
              Masuk untuk mengakses jurnal, buku besar, dan laporan keuangan.
            </p>
          </div>

          <form className="space-y-7" onSubmit={handleSubmit}>
            <div>
              <label htmlFor="email" className="sr-only">
                Email
              </label>
              <input
                id="email"
                name="email"
                required
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                autoComplete="username"
                spellCheck={false}
                enterKeyHint="next"
                placeholder="Email"
                className="min-h-14 min-w-0 w-full rounded-lg border border-[#cbc9d2] bg-white px-5 text-base text-[#373244] outline-none transition placeholder:text-[#767184] focus:border-[#1767e8] focus:ring-4 focus:ring-blue-100 sm:min-h-[60px] sm:text-lg"
              />
            </div>

            <div>
              <label htmlFor="current-password" className="sr-only">
                Password
              </label>
              <div className="flex min-h-14 overflow-hidden rounded-lg border border-[#cbc9d2] bg-white transition focus-within:border-[#1767e8] focus-within:ring-4 focus-within:ring-blue-100 sm:min-h-[60px]">
                <input
                  id="current-password"
                  name="password"
                  required
                  type={showPassword ? "text" : "password"}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  autoComplete="current-password"
                  enterKeyHint="done"
                  placeholder="Password"
                  className="min-w-0 flex-1 bg-transparent px-5 text-base text-[#373244] outline-none placeholder:text-[#767184] sm:text-lg"
                />
                <button
                  type="button"
                  aria-pressed={showPassword}
                  aria-label={
                    showPassword ? "Sembunyikan password" : "Tampilkan password"
                  }
                  onClick={() => setShowPassword((visible) => !visible)}
                  className="grid min-w-14 place-items-center text-[#676176] transition hover:bg-slate-50 hover:text-[#1767e8] focus-visible:outline-2 focus-visible:outline-offset-[-3px] focus-visible:outline-[#1767e8]"
                >
                  {showPassword ? (
                    <EyeOff aria-hidden="true" className="size-5" />
                  ) : (
                    <Eye aria-hidden="true" className="size-5" />
                  )}
                </button>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-4 text-sm sm:text-base">
              <label className="inline-flex min-h-11 cursor-pointer items-center gap-3 text-[#514c60]">
                <input
                  type="checkbox"
                  checked={rememberMe}
                  onChange={(event) => setRememberMe(event.target.checked)}
                  className="size-5 rounded border-[#aaa7b2] accent-[#1767e8]"
                />
                Ingat saya
              </label>
              <button
                type="button"
                onClick={() =>
                  setError(
                    "Fitur lupa password belum tersedia. Silakan hubungi administrator.",
                  )
                }
                className="min-h-11 rounded-md px-1 font-medium text-[#095de6] hover:text-[#074cb8] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#1767e8]"
              >
                Lupa password?
              </button>
            </div>

            {error && (
              <p
                role="alert"
                className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700"
              >
                {error}
              </p>
            )}

            <button
              type="submit"
              disabled={busy}
              className="min-h-12 w-full rounded-full bg-[#095de6] px-6 text-base font-bold text-white shadow-[0_8px_18px_rgba(9,93,230,.2)] transition hover:bg-[#0753ce] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#1767e8] disabled:cursor-wait disabled:opacity-60 sm:min-h-14"
            >
              {busy ? "Memproses..." : "Login"}
            </button>
          </form>
          </div>
        </section>
      </div>
    </main>
  );
}
