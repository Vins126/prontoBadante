"use client";

import { useState, type FormEvent } from "react";

import { useStaffUser } from "@/components/staff/staff-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, toApiError, unwrap, unwrapVoid, useApi, type components } from "@/lib/api/client";
import { roleLabel } from "@/lib/labels";

import { LoadState } from "./common";

type User = components["schemas"]["UserOut"];
type Action = "disable" | "enable" | "totp" | "devices";

const MIN_PASSWORD = 12;
const NEW_USER = { full_name: "", email: "", role: "operator" as User["role"], password: "" };

const ACTIONS: Record<Action, { label: string; ask: string; done: (name: string) => string }> = {
  disable: {
    label: "Disattiva",
    ask: "Esce subito e non può più entrare. Confermi?",
    done: (name) => `Account di ${name} disattivato.`,
  },
  enable: {
    label: "Riattiva",
    ask: "Potrà entrare di nuovo. Confermi?",
    done: (name) => `Account di ${name} riattivato.`,
  },
  totp: {
    label: "Azzera il secondo codice",
    ask: "Se ha perso il telefono. Al prossimo accesso collegherà una nuova app. Verifica prima che sia davvero la persona. Confermi?",
    done: (name) => `Secondo codice di ${name} azzerato.`,
  },
  devices: {
    label: "Dimentica i computer",
    ask: "Se ha perso un computer. Al prossimo accesso servirà di nuovo il codice, ovunque. Confermi?",
    done: (name) => `Computer di ${name} dimenticati.`,
  },
};

async function run(action: Action, user: User): Promise<User> {
  const params = { path: { user_id: user.id } };
  if (action === "devices") {
    unwrapVoid(await api.DELETE("/admin/users/{user_id}/devices", { params }));
    return user;
  }
  if (action === "totp") {
    return unwrap(await api.POST("/admin/users/{user_id}/totp-reset", { params }));
  }
  const body = { is_active: action === "enable" };
  return unwrap(await api.PUT("/admin/users/{user_id}/active", { params, body }));
}

export function Users() {
  const { data, error, refetch } = useApi(
    async (signal) => unwrap(await api.GET("/admin/users", { signal })),
    [],
  );
  const [changed, setChanged] = useState<User[]>([]);
  const [notice, setNotice] = useState("");
  if (error || !data) return <LoadState error={error} refetch={refetch} />;

  const update = (user: User, message: string) => {
    setChanged((list) => [...list.filter((item) => item.id !== user.id), user]);
    setNotice(message);
  };
  const latest = new Map(changed.map((user) => [user.id, user]));
  const users = [
    ...data.map((user) => latest.get(user.id) ?? user),
    ...changed.filter((user) => !data.some((item) => item.id === user.id)),
  ];

  return (
    <div className="space-y-6">
      <p role="status" className="font-bold text-brand empty:hidden">
        {notice}
      </p>
      <ul aria-label="Account" className="divide-y rounded-xl border">
        {users.map((user) => (
          <UserRow key={user.id} user={user} onChanged={update} />
        ))}
      </ul>
      <NewUser onCreated={(user) => update(user, `Account di ${user.full_name} creato.`)} />
    </div>
  );
}

function UserRow({
  user,
  onChanged,
}: {
  user: User;
  onChanged: (user: User, message: string) => void;
}) {
  const me = useStaffUser();
  const [asking, setAsking] = useState<Action | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const actions: Action[] = [user.is_active ? "disable" : "enable"];
  if (user.is_active && user.totp_enabled) actions.push("totp", "devices");

  async function confirm(action: Action) {
    setPending(true);
    setError("");
    try {
      onChanged(await run(action, user), ACTIONS[action].done(user.full_name));
      setAsking(null);
    } catch (err: unknown) {
      setError(toApiError(err).message);
    } finally {
      setPending(false);
    }
  }

  return (
    <li className="space-y-3 p-4">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
        <div className="mr-auto min-w-0 wrap-anywhere">
          <p className="font-bold">
            {user.full_name} {user.id === me?.id && <span className="font-normal">(tu)</span>}
          </p>
          <p className="text-sm text-muted-foreground">{user.email}</p>
        </div>
        <Badge variant={user.role === "admin" ? "default" : "secondary"}>
          {roleLabel[user.role]}
        </Badge>
        {!user.is_active && <Badge variant="destructive">Disattivato</Badge>}
        {user.is_active && !user.totp_enabled && (
          <Badge variant="outline">Secondo codice da attivare</Badge>
        )}
        {user.id !== me?.id && (
          <div className="flex flex-wrap gap-2">
            {actions.map((action) => (
              <Button
                key={action}
                variant="outline"
                className="h-10 px-4"
                aria-label={`${ACTIONS[action].label}: ${user.full_name}`}
                disabled={pending}
                onClick={() => {
                  setError("");
                  setAsking(action);
                }}
              >
                {ACTIONS[action].label}
              </Button>
            ))}
          </div>
        )}
      </div>
      {asking && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg bg-muted p-3 text-sm">
          <p role="status" className="mr-auto">
            {ACTIONS[asking].ask}
          </p>
          <Button className="h-10 px-4" disabled={pending} onClick={() => void confirm(asking)}>
            {pending ? "Un momento..." : "Conferma"}
          </Button>
          <Button
            variant="outline"
            className="h-10 px-4"
            disabled={pending}
            onClick={() => setAsking(null)}
          >
            Indietro
          </Button>
        </div>
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </li>
  );
}

function NewUser({ onCreated }: { onCreated: (user: User) => void }) {
  const [form, setForm] = useState(NEW_USER);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError("");
    try {
      onCreated(unwrap(await api.POST("/admin/users", { body: form })));
      setForm(NEW_USER);
    } catch (err: unknown) {
      setError(toApiError(err).message);
    } finally {
      setPending(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2 className="text-lg font-semibold">Nuovo account</h2>
        </CardTitle>
        <CardDescription className="text-sm">
          Consegna tu la prima password. La persona può cambiarla con &quot;Password
          dimenticata?&quot; nella pagina di accesso.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit} className="grid items-end gap-4 sm:grid-cols-2">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="new-name">Nome e cognome</Label>
            <Input
              id="new-name"
              required
              maxLength={120}
              autoComplete="off"
              value={form.full_name}
              onChange={(e) => setForm({ ...form, full_name: e.target.value })}
              className="h-10"
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="new-email">Email</Label>
            <Input
              id="new-email"
              type="email"
              required
              autoComplete="off"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              className="h-10"
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="new-role">Ruolo</Label>
            <select
              id="new-role"
              value={form.role}
              onChange={(e) => setForm({ ...form, role: e.target.value as User["role"] })}
              className="h-10 rounded-lg border border-input bg-background px-2.5 text-sm focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none"
            >
              <option value="operator">{roleLabel.operator}</option>
              <option value="admin">{roleLabel.admin}</option>
            </select>
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="new-password">Prima password (almeno {MIN_PASSWORD} caratteri)</Label>
            <Input
              id="new-password"
              type="password"
              required
              minLength={MIN_PASSWORD}
              maxLength={128}
              autoComplete="new-password"
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              className="h-10"
            />
          </div>
          {error && (
            <p role="alert" className="text-sm text-destructive sm:col-span-2">
              {error}
            </p>
          )}
          <Button type="submit" disabled={pending} className="h-10 justify-self-start px-4">
            {pending ? "Creazione in corso..." : "Crea l'account"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
