"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { LogOut } from "lucide-react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Toaster } from "@/components/ui/sonner";
import {
  UNAUTHORIZED_EVENT,
  api,
  isUnauthorizedError,
  toApiError,
  unwrap,
  unwrapVoid,
  useApi,
  type components,
} from "@/lib/api/client";
import { roleLabel } from "@/lib/labels";
import { cn } from "@/lib/utils";

import { clearStaffDrafts } from "./drafts";

type MeOut = components["schemas"]["MeOut"];

const StaffUserContext = createContext<MeOut | null>(null);

/**
 * Returns the authenticated staff user loaded by `StaffShell`.
 */
export function useStaffUser(): MeOut | null {
  return useContext(StaffUserContext);
}

export interface StaffShellProps {
  children: ReactNode;
  /** Restricts access to `admin` only (used by `admin/layout.tsx`) or any staff (`operator` | `admin`). */
  requiredRole?: "staff" | "admin";
}

interface NavItem {
  href: string;
  label: string;
  isActive: (pathname: string) => boolean;
  adminOnly?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  {
    href: "/operatore",
    label: "Richieste",
    isActive: (pathname) =>
      pathname === "/operatore" || pathname.startsWith("/operatore/richieste"),
  },
  {
    href: "/operatore/badanti",
    label: "Badanti",
    isActive: (pathname) => pathname.startsWith("/operatore/badanti"),
  },
  {
    href: "/admin",
    label: "Admin",
    isActive: (pathname) => pathname.startsWith("/admin"),
    adminOnly: true,
  },
];

function buildLoginRedirect(pathname: string | null, search = ""): string {
  if (pathname && pathname.startsWith("/") && !pathname.startsWith("/login")) {
    return `/login?next=${encodeURIComponent(`${pathname}${search}`)}`;
  }
  return "/login";
}

export function StaffShell({ children, requiredRole = "staff" }: StaffShellProps) {
  const router = useRouter();
  const pathname = usePathname() ?? "";
  const [isLoggingOut, setIsLoggingOut] = useState(false);

  const {
    data: user,
    error,
    isLoading,
    refetch,
  } = useApi<MeOut>(async (signal) => unwrap(await api.GET("/auth/me", { signal })), []);

  const unauthorized = isUnauthorizedError(error);

  useEffect(() => {
    if (unauthorized) {
      router.replace(buildLoginRedirect(pathname, window.location.search));
    }
  }, [unauthorized, pathname, router]);

  // The session ended while this page was open. Leaving would lose what the person is writing:
  // say so, let them sign in from another tab and carry on when they come back.
  const [expiredFor, setExpiredFor] = useState<MeOut | null>(null);
  const expired = user !== undefined && expiredFor === user;

  useEffect(() => {
    if (!user) return;
    const onUnauthorized = () => setExpiredFor(user);
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, [user]);

  useEffect(() => {
    if (!expired || !user) return;
    const check = async () => {
      if (document.visibilityState === "hidden") return;
      try {
        const me = unwrap(await api.GET("/auth/me"));
        // Another account signed in: nothing on this page belongs to it.
        if (me.id !== user.id) window.location.reload();
        else setExpiredFor(null);
      } catch {
        // Still signed out: the notice stays.
      }
    };
    window.addEventListener("focus", check);
    document.addEventListener("visibilitychange", check);
    return () => {
      window.removeEventListener("focus", check);
      document.removeEventListener("visibilitychange", check);
    };
  }, [expired, user]);

  async function handleLogout() {
    setIsLoggingOut(true);
    try {
      unwrapVoid(await api.POST("/auth/logout"));
      clearStaffDrafts();
      router.replace("/login");
    } catch (err: unknown) {
      const apiError = toApiError(err);
      if (apiError.status === 401) {
        clearStaffDrafts();
        router.replace("/login");
        return;
      }
      toast.error(apiError.message);
    } finally {
      setIsLoggingOut(false);
    }
  }

  if (isLoading || unauthorized) {
    return (
      <div className="flex flex-1 items-center justify-center px-6 py-16">
        <p className="text-base text-muted-foreground">
          {unauthorized ? "Reindirizzamento all'accesso..." : "Verifica sessione in corso..."}
        </p>
        <Toaster />
      </div>
    );
  }

  if (error || !user) {
    return (
      <div className="mx-auto flex w-full max-w-lg flex-1 items-center justify-center px-6 py-16">
        <Card className="w-full">
          <CardHeader>
            <CardTitle>
              <h1 className="text-xl font-bold">Impossibile verificare l&apos;accesso</h1>
            </CardTitle>
            <CardDescription role="alert" className="text-base text-destructive">
              {error?.message ?? "Si è verificato un errore durante la verifica della sessione."}
            </CardDescription>
          </CardHeader>
          <CardFooter className="gap-3">
            <Button type="button" onClick={refetch}>
              Riprova
            </Button>
            <Button variant="outline" asChild>
              <Link href="/login">Vai all&apos;accesso</Link>
            </Button>
          </CardFooter>
        </Card>
        <Toaster />
      </div>
    );
  }

  const isStaff = user.role === "admin" || user.role === "operator";
  const isAuthorized = requiredRole === "admin" ? user.role === "admin" : isStaff;

  if (!isAuthorized) {
    return (
      <div className="mx-auto flex w-full max-w-lg flex-1 items-center justify-center px-6 py-16">
        <Card className="w-full">
          <CardHeader>
            <CardTitle>
              <h1 className="text-xl font-bold">Accesso non autorizzato</h1>
            </CardTitle>
            <CardDescription className="text-base">
              {requiredRole === "admin"
                ? "Questa sezione è riservata agli amministratori."
                : "Questa sezione è riservata agli operatori."}
            </CardDescription>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            Account attuale: <span className="font-medium text-foreground">{user.full_name}</span> (
            {roleLabel[user.role]}).
          </CardContent>
          <CardFooter className="gap-3">
            {isStaff ? (
              <Button asChild>
                <Link href="/operatore">Torna alle richieste</Link>
              </Button>
            ) : (
              <Button asChild>
                <Link href="/badante">Vai al tuo profilo</Link>
              </Button>
            )}
            <Button
              type="button"
              variant="outline"
              onClick={() => void handleLogout()}
              disabled={isLoggingOut}
            >
              Esci
            </Button>
          </CardFooter>
        </Card>
        <Toaster />
      </div>
    );
  }

  const visibleNav = NAV_ITEMS.filter((item) => !item.adminOnly || user.role === "admin");

  return (
    <StaffUserContext.Provider value={user}>
      <div className="flex min-h-full flex-1 flex-col">
        <a
          href="#staff-main-content"
          className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-background focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-foreground focus:shadow-md"
        >
          Salta al contenuto principale
        </a>

        <header className="border-b border-border bg-card">
          <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-3">
            <div className="flex flex-wrap items-center gap-6">
              <Link
                href="/operatore"
                className="text-lg font-bold tracking-tight text-brand hover:opacity-90"
              >
                prontoBadante
              </Link>

              <nav aria-label="Navigazione area riservata">
                <ul className="flex items-center gap-1">
                  {visibleNav.map((item) => {
                    const active = item.isActive(pathname);
                    return (
                      <li key={item.href}>
                        <Link
                          href={item.href}
                          aria-current={active ? "page" : undefined}
                          className={cn(
                            "inline-flex h-9 items-center rounded-md px-3 text-sm font-medium transition-colors",
                            active
                              ? "bg-primary/10 text-primary"
                              : "text-foreground/80 hover:bg-muted hover:text-foreground",
                          )}
                        >
                          {item.label}
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              </nav>
            </div>

            <div className="flex items-center gap-3">
              <div className="flex items-center gap-2 text-sm">
                <Link
                  href="/operatore/account"
                  className="font-medium text-foreground underline-offset-4 hover:underline"
                >
                  {user.full_name}
                </Link>
                <Badge variant={user.role === "admin" ? "default" : "secondary"}>
                  {roleLabel[user.role]}
                </Badge>
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void handleLogout()}
                disabled={isLoggingOut}
                className="h-9 gap-1.5"
              >
                <LogOut className="size-4" aria-hidden="true" />
                <span>{isLoggingOut ? "Uscita..." : "Esci"}</span>
              </Button>
            </div>
          </div>
        </header>

        {expired && (
          <div role="alert" className="sticky top-0 z-40 border-b border-amber-300 bg-amber-50">
            <p className="mx-auto w-full max-w-6xl px-6 py-3 text-base text-amber-950">
              La sessione è scaduta. Quello che hai scritto resta in questa pagina:{" "}
              <a
                href={buildLoginRedirect("/operatore")}
                target="_blank"
                rel="noreferrer"
                className="font-bold underline underline-offset-4"
              >
                accedi in una nuova scheda
              </a>
              , poi torna qui e riprova.
            </p>
          </div>
        )}

        <div id="staff-main-content" tabIndex={-1} className="flex-1 outline-none">
          {children}
        </div>

        <Toaster />
      </div>
    </StaffUserContext.Provider>
  );
}
