"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Eye, EyeOff, KeyRound, ShieldCheck } from "lucide-react";
import QRCode from "qrcode";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  ApiError,
  api,
  statusFallbackMessage,
  toApiError,
  unwrap,
  unwrapVoid,
  type components,
} from "@/lib/api/client";

import { clearChallenge, loadChallenge, saveChallenge } from "./challenge-storage";

type MeOut = components["schemas"]["MeOut"];
type LoginStep = "credentials" | "totp" | "totp-setup";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const TOTP_CODE_RE = /^\d{6}$/;

export function getSafeNextPath(next: string | null): string | null {
  if (!next || !next.startsWith("/")) return null;
  // Let the URL parser decide, as the browser will: it drops tabs and newlines and reads "\" as
  // "/", so "/<tab>/host" and "/\host" are really "//host", another site.
  const base = "http://same-origin.invalid";
  let url: URL;
  try {
    url = new URL(next, base);
  } catch {
    return null;
  }
  const path = `${url.pathname}${url.search}${url.hash}`;
  // "/.//host" stays on this origin but its normalised path is "//host".
  if (url.origin !== base || path.startsWith("//")) return null;
  if (url.pathname === "/login" || url.pathname.startsWith("/login/")) return null;
  return path;
}

export function getDefaultRouteForRole(role: MeOut["role"]): string {
  switch (role) {
    case "admin":
      return "/admin";
    case "operator":
      return "/operatore";
    case "caregiver":
      return "/badante";
  }
}

function extractTotpSecret(otpauthUri: string): string | null {
  try {
    const url = new URL(otpauthUri);
    return url.searchParams.get("secret");
  } catch {
    return null;
  }
}

async function generateQrDataUrl(otpauthUri: string): Promise<string> {
  const svg = await QRCode.toString(otpauthUri, {
    type: "svg",
    width: 220,
    margin: 2,
    errorCorrectionLevel: "M",
  });
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

const COOKIES_BLOCKED =
  "L'accesso è riuscito, ma il browser ha bloccato i cookie che lo ricordano. Attiva i cookie per questo sito e riprova.";

function formatSetupError(error: ApiError): string {
  // The API answers 401 when the short-lived setup cookie is missing or expired, 403 when the
  // account already has an authenticator app.
  if (error.status === 401) {
    return "Non riesco a mostrare il codice QR: l'accesso è scaduto o il browser ha bloccato i cookie. Torna all'accesso e reinserisci email e password.";
  }
  if (error.status === 403) {
    return "Questo account ha già un'app di autenticazione collegata: inserisci il codice a 6 cifre che mostra.";
  }
  return formatLoginError(error, "totp-setup");
}

function formatLoginError(error: ApiError, step: LoginStep): string {
  // API details are in English: map the statuses the login can return to Italian.
  if (error.status === 401) {
    return step === "credentials"
      ? "Email o password non corretti."
      : "Codice di verifica non valido o scaduto.";
  }
  if (error.status === 429) {
    return "Troppi tentativi falliti. Attendi qualche minuto prima di riprovare.";
  }
  return statusFallbackMessage(error.status);
}

export function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [step, setStep] = useState<LoginStep>("credentials");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const [challengeToken, setChallengeToken] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [rememberDevice, setRememberDevice] = useState(false);
  const [otpauthUri, setOtpauthUri] = useState<string | null>(null);
  const [qrDataUrl, setQrDataUrl] = useState<string | null>(null);

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isLoadingSetup, setIsLoadingSetup] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [emailError, setEmailError] = useState<string | null>(null);
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [codeError, setCodeError] = useState<string | null>(null);

  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const totpRef = useRef<HTMLInputElement>(null);

  const signedInRef = useRef(false);

  const nextPath = getSafeNextPath(searchParams.get("next"));
  const requestedSetup = searchParams.get("setup") === "totp";

  const navigateAfterAuth = useCallback(
    async (fallbackRole?: MeOut["role"]) => {
      try {
        const me = unwrap(await api.GET("/auth/me"));
        const target = nextPath ?? getDefaultRouteForRole(me.role);
        router.replace(target);
      } catch (err: unknown) {
        if (toApiError(err).status === 401) {
          // Going on would only bring the person back here, as if the login had not worked.
          setStep("credentials");
          setFormError(COOKIES_BLOCKED);
          return;
        }
        const target =
          nextPath ?? (fallbackRole ? getDefaultRouteForRole(fallbackRole) : "/operatore");
        router.replace(target);
      }
    },
    [nextPath, router],
  );

  const startTotpSetup = useCallback(async () => {
    setIsLoadingSetup(true);
    setFormError(null);
    try {
      const setupData = unwrap(await api.POST("/auth/totp/setup"));
      const dataUrl = await generateQrDataUrl(setupData.otpauth_uri);
      setOtpauthUri(setupData.otpauth_uri);
      setQrDataUrl(dataUrl);
      setStep("totp-setup");
    } catch (err: unknown) {
      const apiError = toApiError(err);
      setFormError(formatSetupError(apiError));
    } finally {
      setIsLoadingSetup(false);
    }
  }, []);

  // Still signed in: no reason to ask for password and code again. Otherwise, after a reload
  // between password and code, go on from the code.
  useEffect(() => {
    let cancelled = false;
    const resume = async () => {
      if (signedInRef.current) {
        // Next keeps this page alive while hidden: after a logout it would show the old code.
        signedInRef.current = false;
        setStep("credentials");
        setPassword("");
        setTotpCode("");
        setRememberDevice(false);
        setChallengeToken("");
        setOtpauthUri(null);
        setQrDataUrl(null);
      }
      try {
        const me = unwrap(await api.GET("/auth/me"));
        if (!cancelled) router.replace(nextPath ?? getDefaultRouteForRole(me.role));
        return;
      } catch {
        // Not signed in (or API unreachable): show the form.
      }
      const saved = loadChallenge();
      if (cancelled || !saved) return;
      try {
        if (saved.setup) {
          const setupData = unwrap(await api.POST("/auth/totp/setup"));
          const dataUrl = await generateQrDataUrl(setupData.otpauth_uri);
          if (cancelled) return;
          setOtpauthUri(setupData.otpauth_uri);
          setQrDataUrl(dataUrl);
        }
        setChallengeToken(saved.token);
        setStep(saved.setup ? "totp-setup" : "totp");
      } catch {
        clearChallenge();
      }
    };
    void resume();
    return () => {
      cancelled = true;
    };
  }, [nextPath, router]);

  useEffect(() => {
    if (!requestedSetup) return;

    let cancelled = false;
    const loadSetup = async () => {
      try {
        const setupData = unwrap(await api.POST("/auth/totp/setup"));
        const dataUrl = await generateQrDataUrl(setupData.otpauth_uri);
        if (cancelled) return;
        setOtpauthUri(setupData.otpauth_uri);
        setQrDataUrl(dataUrl);
        setFormError(null);
        setStep("totp-setup");
      } catch (err: unknown) {
        if (cancelled) return;
        const apiError = toApiError(err);
        setFormError(formatSetupError(apiError));
      }
    };

    void loadSetup();
    return () => {
      cancelled = true;
    };
  }, [requestedSetup]);

  useEffect(() => {
    if (step === "totp" || step === "totp-setup") {
      totpRef.current?.focus();
    }
  }, [step]);

  async function handleCredentialsSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);

    const trimmedEmail = email.trim();
    let nextEmailError: string | null = null;
    let nextPasswordError: string | null = null;

    if (!trimmedEmail || !EMAIL_RE.test(trimmedEmail)) {
      nextEmailError = "Inserisci un indirizzo email valido.";
    }
    if (password.length < 8) {
      nextPasswordError = "La password deve contenere almeno 8 caratteri.";
    }

    setEmailError(nextEmailError);
    setPasswordError(nextPasswordError);

    if (nextEmailError) {
      emailRef.current?.focus();
      return;
    }
    if (nextPasswordError) {
      passwordRef.current?.focus();
      return;
    }

    setIsSubmitting(true);
    try {
      const loginData = unwrap(
        await api.POST("/auth/login", {
          body: { email: trimmedEmail, password },
        }),
      );

      if (loginData.requires_totp) {
        const token = loginData.challenge_token ?? "";
        setChallengeToken(token);
        setTotpCode("");
        setCodeError(null);
        // First-time staff get a setup cookie with the challenge (A2): show the QR code
        // straight away. For enrolled staff the setup call is refused: ask for the code.
        try {
          const setupData = unwrap(await api.POST("/auth/totp/setup"));
          const dataUrl = await generateQrDataUrl(setupData.otpauth_uri);
          setOtpauthUri(setupData.otpauth_uri);
          setQrDataUrl(dataUrl);
          setStep("totp-setup");
          saveChallenge({ token, setup: true });
        } catch {
          setStep("totp");
          saveChallenge({ token, setup: false });
        }
        return;
      }

      // Session cookie was issued directly (caregiver, or staff before TOTP is enabled).
      let me: MeOut | null = null;
      try {
        me = unwrap(await api.GET("/auth/me"));
      } catch {
        // Fallback when /auth/me is unavailable.
      }

      if (me && (me.role === "admin" || me.role === "operator") && !me.totp_enabled) {
        try {
          const setupData = unwrap(await api.POST("/auth/totp/setup"));
          const dataUrl = await generateQrDataUrl(setupData.otpauth_uri);
          setOtpauthUri(setupData.otpauth_uri);
          setQrDataUrl(dataUrl);
          setChallengeToken(loginData.challenge_token ?? "");
          setTotpCode("");
          setCodeError(null);
          setStep("totp-setup");
          return;
        } catch (setupErr: unknown) {
          const apiErr = toApiError(setupErr);
          // Until A2 (TOTP) lands on the API, /auth/totp/setup returns 501: allow staff to proceed.
          if (apiErr.status !== 501) {
            setFormError(formatSetupError(apiErr));
            return;
          }
        }
      }

      signedInRef.current = true;
      const target = nextPath ?? (me ? getDefaultRouteForRole(me.role) : "/operatore");
      router.replace(target);
    } catch (err: unknown) {
      const apiError = toApiError(err);
      setFormError(formatLoginError(apiError, "credentials"));
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleTotpSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);

    const normalizedCode = totpCode.replace(/\s+/g, "");
    if (!TOTP_CODE_RE.test(normalizedCode)) {
      setCodeError("Inserisci un codice numerico di 6 cifre.");
      totpRef.current?.focus();
      return;
    }

    setCodeError(null);
    setIsSubmitting(true);
    try {
      unwrapVoid(
        await api.POST("/auth/totp/verify", {
          body: {
            challenge_token: challengeToken,
            code: normalizedCode,
            remember_device: rememberDevice,
          },
        }),
      );
      clearChallenge();
      signedInRef.current = true;
      await navigateAfterAuth();
    } catch (err: unknown) {
      const apiError = toApiError(err);
      setFormError(formatLoginError(apiError, step));
      totpRef.current?.focus();
    } finally {
      setIsSubmitting(false);
    }
  }

  function handleBackToCredentials() {
    clearChallenge();
    setStep("credentials");
    setFormError(null);
    setCodeError(null);
    setTotpCode("");
    setChallengeToken("");
    setOtpauthUri(null);
    setQrDataUrl(null);
    setTimeout(() => emailRef.current?.focus(), 0);
  }

  const manualSecret = otpauthUri ? extractTotpSecret(otpauthUri) : null;

  return (
    <Card className="w-full max-w-md border-border shadow-sm">
      <CardHeader className="gap-2">
        <div className="flex items-center gap-2 text-brand">
          {step === "credentials" ? (
            <KeyRound className="size-5 shrink-0" aria-hidden="true" />
          ) : (
            <ShieldCheck className="size-5 shrink-0" aria-hidden="true" />
          )}
          <span className="text-sm font-bold tracking-wide uppercase">prontoBadante</span>
        </div>
        <CardTitle>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            {step === "credentials" && "Accesso operatori"}
            {step === "totp" && "Verifica in due passaggi"}
            {step === "totp-setup" && "Configura autenticazione 2FA"}
          </h1>
        </CardTitle>
        <CardDescription className="text-base text-muted-foreground">
          {step === "credentials" &&
            "Inserisci email e password aziendali per accedere all'area riservata."}
          {step === "totp" &&
            "Inserisci il codice a 6 cifre generato dalla tua app di autenticazione."}
          {step === "totp-setup" &&
            "Scansiona il codice QR con la tua app di autenticazione (es. Google Authenticator, FreeOTP) e inserisci il codice generato."}
        </CardDescription>
      </CardHeader>

      <CardContent>
        {formError && (
          <div
            role="alert"
            className="mb-5 rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm font-medium text-destructive"
          >
            {formError}
          </div>
        )}

        {step === "credentials" ? (
          <form onSubmit={handleCredentialsSubmit} noValidate className="flex flex-col gap-5">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="email" className="text-base font-medium">
                Email
              </Label>
              <Input
                ref={emailRef}
                id="email"
                name="email"
                type="email"
                autoComplete="username"
                spellCheck={false}
                autoCapitalize="none"
                enterKeyHint="next"
                required
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  if (emailError) setEmailError(null);
                }}
                aria-invalid={emailError ? "true" : "false"}
                aria-describedby={emailError ? "email-error" : undefined}
                placeholder="operatore@example.org"
                className="h-11 text-base"
              />
              {emailError && (
                <p id="email-error" className="text-sm text-destructive">
                  {emailError}
                </p>
              )}
            </div>

            <div className="flex flex-col gap-1.5">
              <Label htmlFor="password" className="text-base font-medium">
                Password
              </Label>
              <div className="relative flex items-center">
                <Input
                  ref={passwordRef}
                  id="password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  enterKeyHint="done"
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    if (passwordError) setPasswordError(null);
                  }}
                  aria-invalid={passwordError ? "true" : "false"}
                  aria-describedby={passwordError ? "password-error" : undefined}
                  className="h-11 pr-12 text-base"
                />
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-pressed={showPassword}
                  aria-label={showPassword ? "Nascondi password" : "Mostra password"}
                  className="absolute right-1.5 size-9 text-muted-foreground hover:text-foreground"
                >
                  {showPassword ? (
                    <EyeOff className="size-4" aria-hidden="true" />
                  ) : (
                    <Eye className="size-4" aria-hidden="true" />
                  )}
                </Button>
              </div>
              {passwordError && (
                <p id="password-error" className="text-sm text-destructive">
                  {passwordError}
                </p>
              )}
            </div>

            <Button
              type="submit"
              size="lg"
              disabled={isSubmitting}
              className="h-11 w-full text-base"
            >
              {isSubmitting ? "Accesso in corso..." : "Accedi"}
            </Button>
            <Link
              href="/login/password"
              className="self-start text-base font-bold text-brand underline underline-offset-4"
            >
              Password dimenticata?
            </Link>
          </form>
        ) : (
          <form onSubmit={handleTotpSubmit} noValidate className="flex flex-col gap-5">
            {step === "totp-setup" && qrDataUrl && (
              <div className="flex flex-col items-center gap-3 rounded-lg border border-border bg-muted/40 p-4">
                <Image
                  src={qrDataUrl}
                  alt="Codice QR per configurare l'app di autenticazione"
                  width={220}
                  height={220}
                  unoptimized
                  className="rounded-md bg-white p-2 shadow-xs"
                />
                {manualSecret && (
                  <details className="w-full text-sm text-muted-foreground">
                    <summary className="cursor-pointer font-medium text-foreground">
                      Non riesci a scansionare il codice QR?
                    </summary>
                    <p className="mt-2">
                      Inserisci manualmente questa chiave nella tua app di autenticazione:
                    </p>
                    <code className="mt-1 block break-all rounded bg-background px-2.5 py-1.5 font-mono text-sm text-foreground ring-1 ring-border">
                      {manualSecret}
                    </code>
                  </details>
                )}
              </div>
            )}

            <div className="flex flex-col gap-1.5">
              <Label htmlFor="totp-code" className="text-base font-medium">
                Codice di verifica (6 cifre)
              </Label>
              <p id="totp-hint" className="text-sm text-muted-foreground">
                Digita le 6 cifre mostrate nella tua app di autenticazione.
              </p>
              <Input
                ref={totpRef}
                id="totp-code"
                name="code"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                spellCheck={false}
                autoCapitalize="none"
                pattern="\d{6}"
                maxLength={6}
                enterKeyHint="done"
                required
                value={totpCode}
                onChange={(e) => {
                  const digitsOnly = e.target.value.replace(/\D/g, "").slice(0, 6);
                  setTotpCode(digitsOnly);
                  if (codeError) setCodeError(null);
                }}
                aria-invalid={codeError ? "true" : "false"}
                aria-describedby={codeError ? "totp-hint totp-error" : "totp-hint"}
                placeholder="123456"
                className="h-12 text-center font-mono text-xl tracking-[0.35em]"
              />
              {codeError && (
                <p id="totp-error" className="text-sm text-destructive">
                  {codeError}
                </p>
              )}
            </div>

            <div className="flex items-start gap-2.5">
              <input
                id="remember-device"
                type="checkbox"
                checked={rememberDevice}
                onChange={(e) => setRememberDevice(e.target.checked)}
                aria-describedby="remember-device-hint"
                className="mt-0.5 size-5 shrink-0 accent-brand"
              />
              <div className="flex flex-col gap-1">
                <Label htmlFor="remember-device" className="text-base font-medium">
                  Ricorda questo computer per 30 giorni
                </Label>
                <p id="remember-device-hint" className="text-sm text-muted-foreground">
                  Al prossimo accesso basterà la password. Non usarlo su un computer condiviso.
                </p>
              </div>
            </div>

            <Button
              type="submit"
              size="lg"
              disabled={isSubmitting}
              className="h-11 w-full text-base"
            >
              {isSubmitting
                ? "Verifica in corso..."
                : step === "totp-setup"
                  ? "Attiva e accedi"
                  : "Verifica codice"}
            </Button>

            <div className="flex flex-col gap-2 pt-1">
              {step === "totp" && (
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => void startTotpSetup()}
                  disabled={isLoadingSetup || isSubmitting}
                  className="h-10 w-full"
                >
                  {isLoadingSetup
                    ? "Caricamento codice QR..."
                    : "Prima configurazione? Mostra codice QR"}
                </Button>
              )}
              <Button
                type="button"
                variant="ghost"
                onClick={handleBackToCredentials}
                disabled={isSubmitting}
                className="h-10 w-full"
              >
                Torna all&apos;accesso
              </Button>
            </div>
          </form>
        )}
      </CardContent>

      <CardFooter className="justify-between text-sm text-muted-foreground">
        <Link href="/" className="underline underline-offset-4 hover:text-foreground">
          Torna alla home
        </Link>
      </CardFooter>
    </Card>
  );
}
