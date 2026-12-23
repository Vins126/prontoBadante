"use client";

import Link from "next/link";
import { useRef, useState, type FormEvent } from "react";
import { Eye, EyeOff } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, toApiError, unwrapVoid } from "@/lib/api/client";

const MIN_LENGTH = 12;
const MAX_LENGTH = 128;
const LINK = "text-base font-bold text-brand underline underline-offset-4";

export function NewPasswordForm() {
  const [password, setPassword] = useState("");
  const [visible, setVisible] = useState(false);
  const [short, setShort] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [state, setState] = useState<"form" | "pending" | "done" | "expired">("form");
  const passwordRef = useRef<HTMLInputElement>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (password.length < MIN_LENGTH) {
      setShort(true);
      passwordRef.current?.focus();
      return;
    }
    // The token is after "#": the browser never sends it with the address of the page.
    const token = window.location.hash.slice(1);
    setState("pending");
    try {
      unwrapVoid(await api.POST("/auth/password-reset/confirm", { body: { token, password } }));
      setPassword("");
      setState("done");
    } catch (err: unknown) {
      const apiError = toApiError(err);
      if (apiError.status === 400) {
        setState("expired");
        return;
      }
      setError(apiError.message);
      setState("form");
    }
  }

  if (state === "done" || state === "expired") {
    return (
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle>
            <h1 className="text-2xl font-bold">
              {state === "done" ? "Password cambiata" : "Link non più valido"}
            </h1>
          </CardTitle>
          <CardDescription role={state === "done" ? "status" : "alert"} className="text-base">
            {state === "done"
              ? "Ora puoi entrare con la nuova password. Sugli altri dispositivi dovrai accedere di nuovo."
              : "Il link è scaduto o è già stato usato. Chiedine uno nuovo."}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Link href={state === "done" ? "/login" : "/login/password"} className={LINK}>
            {state === "done" ? "Vai all'accesso" : "Chiedi un nuovo link"}
          </Link>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card className="w-full max-w-md">
      <CardHeader>
        <CardTitle>
          <h1 className="text-2xl font-bold">Scegli una nuova password</h1>
        </CardTitle>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-5">
          {error && (
            <p role="alert" className="text-base text-destructive">
              {error}
            </p>
          )}
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="password" className="text-base font-medium">
              Nuova password
            </Label>
            <p id="password-hint" className="text-base text-muted-foreground">
              Almeno {MIN_LENGTH} caratteri.
            </p>
            <div className="relative flex items-center">
              <Input
                ref={passwordRef}
                id="password"
                name="password"
                type={visible ? "text" : "password"}
                autoComplete="new-password"
                required
                minLength={MIN_LENGTH}
                maxLength={MAX_LENGTH}
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  setShort(false);
                }}
                aria-invalid={short}
                aria-describedby={short ? "password-hint password-error" : "password-hint"}
                className="h-11 pr-12 text-base"
              />
              <Button
                type="button"
                variant="ghost"
                size="icon"
                onClick={() => setVisible((prev) => !prev)}
                aria-pressed={visible}
                aria-label={visible ? "Nascondi password" : "Mostra password"}
                className="absolute right-1.5 size-9 text-muted-foreground hover:text-foreground"
              >
                {visible ? (
                  <EyeOff className="size-4" aria-hidden="true" />
                ) : (
                  <Eye className="size-4" aria-hidden="true" />
                )}
              </Button>
            </div>
            {short && (
              <p id="password-error" className="text-sm text-destructive">
                La password deve contenere almeno {MIN_LENGTH} caratteri.
              </p>
            )}
          </div>
          <Button
            type="submit"
            size="lg"
            disabled={state === "pending"}
            className="h-11 w-full text-base"
          >
            {state === "pending" ? "Salvataggio in corso..." : "Salva la password"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
