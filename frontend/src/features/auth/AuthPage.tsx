import { useState } from "react";
import {
  Layers3,
  Workflow,
  Table2,
  ShieldCheck,
  ArrowRight,
} from "lucide-react";
import { api, setAccess } from "../../api/client";
import { Field, useAction } from "../../components/ui";
type Step =
  | "login"
  | "register"
  | "forgot"
  | "verify"
  | "login-code"
  | "reset-code"
  | "reset"
  | "resend";
export default function AuthPage({ done }: { done: () => void }) {
  const [step, set] = useState<Step>("login"),
    [challenge, id] = useState(""),
    [reset, rt] = useState(""),
    [email, em] = useState(""),
    [info, note] = useState("");
  const a = useAction();
  const titles: Record<Step, string> = {
    login: "Welcome back",
    register: "Create your account",
    forgot: "Recover your account",
    verify: "Verify your email",
    "login-code": "Confirm your sign-in",
    "reset-code": "Verify recovery code",
    reset: "Choose a new password",
    resend: "Request a verification code",
  };
  async function submit(form: HTMLFormElement) {
    const f = Object.fromEntries(new FormData(form));
    note("");
    const post = (p: string, data: any) =>
      api("/auth/" + p, "POST", data, false);
    if (step === "login" || step === "register") {
      const r = await post(step, f);
      if (r.challenge_id) {
        id(r.challenge_id);
        set(step === "login" ? "login-code" : "verify");
      } else if (r.access_token) {
        setAccess(r.access_token);
        done();
      } else {
        set("login");
        note("Account created. Sign in to continue.");
      }
      return;
    }
    if (step === "forgot" || step === "resend") {
      const r = await post(
        step === "forgot" ? "forgot-password" : "verify-email/request",
        { email },
      );
      id(r.challenge_id);
      set(step === "forgot" ? "reset-code" : "verify");
      return;
    }
    if (step === "reset") {
      await post("reset-password", {
        reset_token: reset,
        new_password: f.password,
      });
      set("login");
      note("Password changed. Sign in to continue.");
      return;
    }
    const p =
      step === "verify"
        ? "verify-email/confirm"
        : step === "login-code"
          ? "login/confirm"
          : "forgot-password/verify";
    const r = await post(p, { challenge_id: challenge, otp: f.otp });
    if (r.reset_token) {
      rt(r.reset_token);
      set("reset");
    } else if (r.access_token) {
      setAccess(r.access_token);
      done();
    } else {
      set("login");
      note("Email verified. Sign in to continue.");
    }
  }
  return (
    <main className="auth">
      <aside>
        <div className="brand">
          <Layers3 /> DataForge
        </div>
        <div className="diagram">
          <Table2 />
          <i />
          <Workflow />
          <i />
          <ShieldCheck />
        </div>
        <h2>From raw data to published datasets.</h2>
        <p>Import, clean, and share your data in one workspace.</p>
      </aside>
      <section>
        <div className="authbox">
          <h1>{titles[step]}</h1>
          <p>
            {step.includes("code") || step === "verify"
              ? "Enter the code sent to your email."
              : step === "login"
                ? "Sign in to your DataForge workspace."
                : ""}
          </p>
          {info && <p role="status">{info}</p>}
          <form
            key={step}
            onSubmit={(e) => {
              e.preventDefault();
              void a.run(() => submit(e.currentTarget), "");
            }}
          >
            {["login", "register", "forgot", "resend"].includes(step) && (
              <Field label="Email">
                <input
                  required
                  name="email"
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => em(e.target.value)}
                />
              </Field>
            )}
            {step === "register" && (
              <Field label="Username">
                <input required name="username" autoComplete="username" />
              </Field>
            )}
            {["login", "register", "reset"].includes(step) && (
              <Field label="Password">
                <input
                  name="password"
                  required
                  minLength={step === "login" ? 1 : 12}
                  type="password"
                  autoComplete={
                    step === "login" ? "current-password" : "new-password"
                  }
                />
              </Field>
            )}
            {["verify", "login-code", "reset-code"].includes(step) && (
              <Field label="Verification code">
                <input
                  name="otp"
                  autoComplete="one-time-code"
                  required
                  inputMode="numeric"
                  minLength={6}
                  maxLength={10}
                />
              </Field>
            )}
            <button className="primary" disabled={a.busy}>
              {step === "login"
                ? "Sign in"
                : step === "register"
                  ? "Create account"
                  : "Continue"}{" "}
              <ArrowRight size={16} />
            </button>
            {a.feedback}
          </form>
          <div className="authlinks">
            {(step === "login"
              ? ["register", "forgot", "resend"]
              : ["login"]
            ).map((s) => (
              <button
                key={s}
                onClick={() => {
                  set(s as Step);
                  note("");
                }}
              >
                {s === "register"
                  ? "Create an account"
                  : s === "forgot"
                    ? "Forgot password?"
                    : s === "resend"
                      ? "Verify email"
                      : "Back to sign in"}
              </button>
            ))}
          </div>
        </div>
      </section>
    </main>
  );
}
