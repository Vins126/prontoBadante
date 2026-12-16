"use client";

import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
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
  const [results, setResults] = useState<MunicipalityOut[]>([]);
  const [isOpen, setIsOpen] = useState(false);
  const [isSearching, setIsSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [activeIndex, setActiveIndex] = useState(-1);
  const [hasSearched, setHasSearched] = useState(false);
  const lastQueryRef = useRef<string>("");

  const trimmedQuery = query.replace(/\0/g, "").trim().slice(0, MAX_QUERY_LENGTH);

  useEffect(() => {
    if (selected && query === "") {
      setQuery(selected.name);
    }
  }, [selected, query]);

  useEffect(() => {
    // Do not auto-open dropdown if the text already matches the selected municipality.
    if (selected && trimmedQuery.toLowerCase() === selected.name.toLowerCase()) {
      setResults([]);
      setIsOpen(false);
      setIsSearching(false);
      setSearchError(null);
      setHasSearched(false);
      return;
    }

    if (trimmedQuery.length < 2) {
      setResults([]);
      setIsOpen(false);
      setIsSearching(false);
      setSearchError(null);
      setHasSearched(false);
      setActiveIndex(-1);
      return;
    }

    const controller = new AbortController();
    const currentQuery = trimmedQuery;
    lastQueryRef.current = currentQuery;

    const timer = window.setTimeout(async () => {
      setIsSearching(true);
      setSearchError(null);
      try {
        const items = unwrap(
          await api.GET("/reference/municipalities", {
            params: { query: { q: currentQuery, limit: 10 } },
            signal: controller.signal,
          }),
        );
        if (controller.signal.aborted || lastQueryRef.current !== currentQuery) return;
        setResults(items);
        setIsOpen(true);
        setHasSearched(true);
        setActiveIndex(items.length > 0 ? 0 : -1);
      } catch (err: unknown) {
        if (controller.signal.aborted) return;
        const apiError = toApiError(err);
        setSearchError(apiError.message);
        setResults([]);
        setIsOpen(false);
        setHasSearched(true);
      } finally {
        if (!controller.signal.aborted) {
          setIsSearching(false);
        }
      }
    }, DEBOUNCE_MS);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [trimmedQuery, selected]);

  function chooseMunicipality(item: MunicipalityOut) {
    onSelect({
      istat_code: item.istat_code,
      name: item.name,
      province: item.province,
      cap: item.cap,
    });
    setQuery(item.name);
    setResults([]);
    setIsOpen(false);
    setActiveIndex(-1);
    setHasSearched(false);
    setSearchError(null);
  }

  function handleClearSelection() {
    onSelect(null);
    setQuery("");
    setResults([]);
    setIsOpen(false);
    setActiveIndex(-1);
    setHasSearched(false);
    setSearchError(null);
    window.setTimeout(() => inputRef?.current?.focus(), 0);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.nativeEvent.isComposing) return;

    if (event.key === "ArrowDown") {
      if (results.length > 0) {
        event.preventDefault();
        setIsOpen(true);
        setActiveIndex((prev) => (prev + 1) % results.length);
      }
    } else if (event.key === "ArrowUp") {
      if (results.length > 0) {
        event.preventDefault();
        setIsOpen(true);
        setActiveIndex((prev) => (prev <= 0 ? results.length - 1 : prev - 1));
      }
    } else if (event.key === "Enter" && isOpen && activeIndex >= 0 && results[activeIndex]) {
      event.preventDefault();
      chooseMunicipality(results[activeIndex]);
    } else if (event.key === "Escape") {
      if (isOpen) {
        event.preventDefault();
        setIsOpen(false);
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
          aria-expanded={isOpen && results.length > 0}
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

      {isOpen && results.length > 0 && (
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

      {!isSearching &&
        hasSearched &&
        !searchError &&
        results.length === 0 &&
        !selected &&
        trimmedQuery.length >= 2 && (
          <p className="text-base text-muted-foreground" role="status" aria-live="polite">
            Nessun comune trovato per &ldquo;{trimmedQuery}&rdquo;. Controlla il nome e riprova.
          </p>
        )}

      {selected && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border-2 border-brand bg-accent/60 px-4 py-3.5">
          <div className="flex items-center gap-3">
            <Check className="size-6 shrink-0 text-brand" aria-hidden="true" />
            <div>
              <p className="text-sm font-bold uppercase tracking-wide text-brand">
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
