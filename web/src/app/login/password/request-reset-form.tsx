"use client";

import Link from "next/link";
import { useRef, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, toApiError, unwrapVoid } from "@/lib/api/client";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function RequestResetForm() {
  const [email, setEmail] = useState("");
  const [invalid, setInvalid] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const emailRef = useRef<HTMLInputElement>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const address = email.trim();
    setError(null);
    if (!EMAIL_RE.test(address)) {
      setInvalid(true);
      emailRef.current?.focus();
      return;
    }
    setPending(true);
    try {
      unwrapVoid(await api.POST("/auth/password-reset", { body: { email: address } }));
      setSentTo(address);
    } catch (err: unknown) {
      const apiError = toApiError(err);
      setError(
        apiError.status === 429
          ? "Hai già chiesto più volte. Controlla la posta, anche lo spam, o riprova tra un'ora."
          : apiError.message,
      );
    } finally {
      setPending(false);
    }
  }

  return (
    <Card className="w-full max-w-md">
      <CardHeader>
        <CardTitle>
          <h1 className="text-2xl font-bold">
            {sentTo ? "Controlla la posta" : "Password dimenticata"}
          </h1>
        </CardTitle>
        <CardDescription className="text-base">
          {sentTo ? (
            <span role="status">
              Se {sentTo} ha un account, tra poco arriva un&apos;email con un link per scegliere una
              nuova password. Il link vale 30 minuti. Se non la trovi, guarda anche nello spam.
            </span>
          ) : (
            "Scrivi la tua email: ti mandiamo un link per sceglierne una nuova."
          )}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        {!sentTo && (
          <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-5">
            {error && (
              <p role="alert" className="text-base text-destructive">
                {error}
              </p>
            )}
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
                autoCapitalize="none"
                spellCheck={false}
                required
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  setInvalid(false);
                }}
                aria-invalid={invalid}
                aria-describedby={invalid ? "email-error" : undefined}
                className="h-11 text-base"
              />
              {invalid && (
                <p id="email-error" className="text-sm text-destructive">
                  Inserisci un indirizzo email valido.
                </p>
              )}
            </div>
            <Button type="submit" size="lg" disabled={pending} className="h-11 w-full text-base">
              {pending ? "Invio in corso..." : "Mandami il link"}
            </Button>
          </form>
        )}
        <p>
          <Link
            href="/login"
            className="text-base font-bold text-brand underline underline-offset-4"
          >
            Torna all&apos;accesso
          </Link>
        </p>
      </CardContent>
    </Card>
  );
}
