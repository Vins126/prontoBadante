"use client";

import { useEffect, useId, useState, type KeyboardEvent } from "react";
import { Check, MapPin, Search, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, toApiError, unwrap } from "@/lib/api/client";

import type { MunicipalityOut, SelectedMunicipality } from "./types";

interface MunicipalityComboboxProps {
  inputId: string;
  selected: SelectedMunicipality | null;
  error?: string;
  errorId?: string;
  hintId: string;
  onSelect: (municipality: SelectedMunicipality | null) => void;
  inputRef?: React.RefObject<HTMLInputElement | null>;
}

interface SearchResult {
  query: string;
  items: MunicipalityOut[];
  error: string | null;
}

const DEBOUNCE_MS = 200;
const MAX_QUERY_LENGTH = 60;

function formatMunicipality(item: Pick<MunicipalityOut, "name" | "province" | "cap">): string {
  return `${item.name} (${item.province}) — CAP ${item.cap}`;
}

export function MunicipalityCombobox({
  inputId,
  selected,
  error,
  errorId,
  hintId,
  onSelect,
  inputRef,
}: MunicipalityComboboxProps) {
  const listboxId = useId();
  const [query, setQuery] = useState(selected ? selected.name : "");
  // The last finished search. It counts only while it matches the text in the box.
  const [search, setSearch] = useState<SearchResult | null>(null);
  const [isDismissed, setIsDismissed] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);

  const trimmedQuery = query.replace(/\0/g, "").trim().slice(0, MAX_QUERY_LENGTH);
  const matchesSelection =
    selected !== null && trimmedQuery.toLowerCase() === selected.name.toLowerCase();
  const shouldSearch = trimmedQuery.length >= 2 && !matchesSelection;

  useEffect(() => {
    if (!shouldSearch) return;
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      let result: SearchResult;
      try {
        const items = unwrap(
          await api.GET("/reference/municipalities", {
            params: { query: { q: trimmedQuery, limit: 10 } },
            signal: controller.signal,
          }),
        );
        result = { query: trimmedQuery, items, error: null };
      } catch (err: unknown) {
        result = { query: trimmedQuery, items: [], error: toApiError(err).message };
      }
      if (controller.signal.aborted) return;
      setSearch(result);
      setIsDismissed(false);
      setActiveIndex(0);
    }, DEBOUNCE_MS);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [trimmedQuery, shouldSearch]);

  const current = shouldSearch && search?.query === trimmedQuery ? search : null;
  const results = current?.items ?? [];
  const searchError = current?.error ?? null;
  const isSearching = shouldSearch && current === null;
  const isOpen = results.length > 0 && !isDismissed;

  function chooseMunicipality(item: MunicipalityOut) {
    onSelect({
      istat_code: item.istat_code,
      name: item.name,
      province: item.province,
      cap: item.cap,
    });
    setQuery(item.name);
    setActiveIndex(-1);
  }

  function handleClearSelection() {
    onSelect(null);
    setQuery("");
    setActiveIndex(-1);
    window.setTimeout(() => inputRef?.current?.focus(), 0);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.nativeEvent.isComposing) return;

    if (event.key === "ArrowDown") {
      if (results.length > 0) {
        event.preventDefault();
        setIsDismissed(false);
        setActiveIndex((prev) => (prev + 1) % results.length);
      }
    } else if (event.key === "ArrowUp") {
      if (results.length > 0) {
        event.preventDefault();
        setIsDismissed(false);
        setActiveIndex((prev) => (prev <= 0 ? results.length - 1 : prev - 1));
      }
    } else if (event.key === "Enter" && isOpen && activeIndex >= 0 && results[activeIndex]) {
      event.preventDefault();
      chooseMunicipality(results[activeIndex]);
    } else if (event.key === "Escape") {
      if (isOpen) {
        event.preventDefault();
        setIsDismissed(true);
        setActiveIndex(-1);
      }
    }
  }

  const describedBy = [hintId, error && errorId ? errorId : null].filter(Boolean).join(" ");
  const activeOptionId =
    isOpen && activeIndex >= 0 && results[activeIndex]
      ? `${listboxId}-opt-${results[activeIndex].istat_code}`
      : undefined;

  return (
    <div className="flex flex-col gap-3">
      <div className="relative">
        <Search
          className="pointer-events-none absolute top-1/2 left-3.5 size-5 -translate-y-1/2 text-muted-foreground"
          aria-hidden="true"
        />
        <Input
          ref={inputRef}
          id={inputId}
          name="municipality_search"
          type="text"
          role="combobox"
          autoComplete="off"
          spellCheck={false}
          maxLength={MAX_QUERY_LENGTH}
          enterKeyHint="search"
          aria-autocomplete="list"
          aria-expanded={isOpen}
          aria-controls={listboxId}
          aria-activedescendant={activeOptionId}
          aria-invalid={error ? "true" : "false"}
          aria-describedby={describedBy || undefined}
          placeholder="Es. Bologna, Modena, Rimini..."
          value={query}
          onChange={(e) => {
            const nextValue = e.target.value.replace(/\0/g, "");
            setQuery(nextValue);
            if (selected && nextValue.trim().toLowerCase() !== selected.name.toLowerCase()) {
              onSelect(null);
            }
          }}
          onKeyDown={handleKeyDown}
          className="min-h-14 pl-11 pr-4 text-lg"
        />
      </div>

      {isSearching && (
        <p className="text-base text-muted-foreground" role="status" aria-live="polite">
          Ricerca comuni in corso...
        </p>
      )}

      {searchError && (
        <p
          role="alert"
          className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-base font-medium text-destructive"
        >
          {searchError}
        </p>
      )}

      {isOpen && (
        <div
          id={listboxId}
          role="listbox"
          aria-label="Comuni trovati"
          className="flex flex-col divide-y divide-border overflow-hidden rounded-xl border-2 border-input bg-card shadow-sm"
        >
          {results.map((item, idx) => {
            const isActive = idx === activeIndex;
            const isChosen = selected?.istat_code === item.istat_code;
            return (
              <button
                key={item.istat_code}
                id={`${listboxId}-opt-${item.istat_code}`}
                type="button"
                role="option"
                aria-selected={isActive || isChosen}
                onMouseEnter={() => setActiveIndex(idx)}
                onClick={() => chooseMunicipality(item)}
                className={`flex min-h-14 w-full items-center justify-between gap-3 px-4 py-3 text-left text-lg transition-colors motion-reduce:transition-none ${
                  isActive
                    ? "bg-accent font-bold text-foreground"
                    : "bg-card text-foreground hover:bg-muted"
                }`}
              >
                <span className="flex items-center gap-3">
                  <MapPin className="size-5 shrink-0 text-brand" aria-hidden="true" />
                  <span>{formatMunicipality(item)}</span>
                </span>
                {isChosen && <Check className="size-5 shrink-0 text-brand" aria-hidden="true" />}
              </button>
            );
          })}
        </div>
      )}

      {current && !searchError && results.length === 0 && (
        <p className="text-base text-muted-foreground" role="status" aria-live="polite">
          Nessun comune trovato per &ldquo;{trimmedQuery}&rdquo;. Controlla il nome e riprova.
        </p>
      )}

      {selected && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border-2 border-brand bg-accent/60 px-4 py-3.5">
          <div className="flex items-center gap-3">
            <Check className="size-6 shrink-0 text-brand" aria-hidden="true" />
            <div>
              <p className="text-base font-bold uppercase tracking-wide text-brand">
                Comune selezionato
              </p>
              <p className="text-lg font-bold text-foreground">{formatMunicipality(selected)}</p>
            </div>
          </div>
          <Button
            type="button"
            variant="outline"
            onClick={handleClearSelection}
            className="min-h-12 px-4 text-base font-bold"
          >
            <X className="size-5" aria-hidden="true" />
            Cambia comune
          </Button>
        </div>
      )}
    </div>
  );
}
