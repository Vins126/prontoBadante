"use client";

import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { Check, Loader2, MapPin } from "lucide-react";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, extractProblemMessage, toApiError, unwrap } from "@/lib/api/client";
import { useTranslator } from "@/lib/i18n/context";

import { hasNul } from "./form-state";
import type { MunicipalityOut } from "./labels";

export interface MunicipalityComboboxProps {
  id?: string;
  selected: MunicipalityOut | null;
  onSelect: (municipality: MunicipalityOut | null) => void;
  error?: string;
  onClearError?: () => void;
  onBlur?: () => void;
}

const DEBOUNCE_MS = 180;
const MAX_QUERY_LENGTH = 60;

export function formatMunicipalityLabel(item: MunicipalityOut): string {
  return `${item.name} (${item.province}) — CAP ${item.cap}`;
}

export function MunicipalityCombobox({
  id = "municipality-input",
  selected,
  onSelect,
  error,
  onClearError,
  onBlur,
}: MunicipalityComboboxProps) {
  const { t, message } = useTranslator();
  const listboxId = useId();
  const hintId = `${id}-hint`;
  const errorId = `${id}-error`;

  const [query, setQuery] = useState<string>(() =>
    selected ? formatMunicipalityLabel(selected) : "",
  );
  const [results, setResults] = useState<MunicipalityOut[]>([]);
  const [isOpen, setIsOpen] = useState(false);
  const [isSearching, setIsSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [activeIndex, setActiveIndex] = useState<number>(-1);

  const containerRef = useRef<HTMLDivElement>(null);

  const trimmedQuery = query.trim();
  const isSelectedDisplay = selected !== null && query === formatMunicipalityLabel(selected);
  const shouldSearch =
    !isSelectedDisplay &&
    trimmedQuery.length >= 2 &&
    trimmedQuery.length <= MAX_QUERY_LENGTH &&
    !hasNul(query);

  useEffect(() => {
    if (!shouldSearch) return;

    const controller = new AbortController();
    let cancelled = false;

    const timer = setTimeout(() => {
      if (cancelled || controller.signal.aborted) return;
      setIsSearching(true);
      setSearchError(null);

      void (async () => {
        try {
          const data = unwrap(
            await api.GET("/reference/municipalities", {
              params: { query: { q: trimmedQuery, limit: 10 } },
              signal: controller.signal,
            }),
          );
          if (cancelled || controller.signal.aborted) return;
          setResults(data);
          setActiveIndex(data.length > 0 ? 0 : -1);
          setIsOpen(true);
        } catch (err: unknown) {
          if (cancelled || controller.signal.aborted) return;
          if (err instanceof DOMException && err.name === "AbortError") return;
          const apiErr = toApiError(err);
          setResults([]);
          setActiveIndex(-1);
          setIsOpen(true);
          setSearchError(extractProblemMessage(apiErr, apiErr.status));
        } finally {
          if (!cancelled && !controller.signal.aborted) {
            setIsSearching(false);
          }
        }
      })();
    }, DEBOUNCE_MS);

    return () => {
      cancelled = true;
      clearTimeout(timer);
      controller.abort();
    };
  }, [shouldSearch, trimmedQuery]);

  function handleSelect(item: MunicipalityOut) {
    setQuery(formatMunicipalityLabel(item));
    setResults([]);
    setIsOpen(false);
    setActiveIndex(-1);
    setSearchError(null);
    setIsSearching(false);
    onSelect(item);
    onClearError?.();
  }

  function handleInputChange(nextValue: string) {
    setQuery(nextValue);
    onClearError?.();

    if (selected && nextValue !== formatMunicipalityLabel(selected)) {
      onSelect(null);
    }

    const nextTrimmed = nextValue.trim();
    if (nextTrimmed.length < 2 || nextTrimmed.length > MAX_QUERY_LENGTH || hasNul(nextValue)) {
      setResults([]);
      setIsOpen(false);
      setIsSearching(false);
      setSearchError(null);
      setActiveIndex(-1);
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.nativeEvent.isComposing) return;

    if (event.key === "ArrowDown") {
      if (results.length > 0) {
        event.preventDefault();
        setIsOpen(true);
        setActiveIndex((prev) => (prev < results.length - 1 ? prev + 1 : 0));
      }
      return;
    }

    if (event.key === "ArrowUp") {
      if (results.length > 0) {
        event.preventDefault();
        setIsOpen(true);
        setActiveIndex((prev) => (prev > 0 ? prev - 1 : results.length - 1));
      }
      return;
    }

    if (event.key === "Enter" && isOpen && activeIndex >= 0 && activeIndex < results.length) {
      event.preventDefault();
      handleSelect(results[activeIndex]);
      return;
    }

    if (event.key === "Escape" && isOpen) {
      event.preventDefault();
      setIsOpen(false);
      setActiveIndex(-1);
    }
  }

  const showListbox = isOpen && results.length > 0;
  const showEmptyOrError = isOpen && results.length === 0 && (searchError !== null || !isSearching);
  const activeOptionId =
    showListbox && activeIndex >= 0 && activeIndex < results.length
      ? `${listboxId}-opt-${activeIndex}`
      : undefined;

  const describedBy = [hintId, error ? errorId : null].filter(Boolean).join(" ");

  return (
    <div ref={containerRef} className="relative flex flex-col gap-1.5">
      <Label htmlFor={id} className="text-base font-medium">
        {t("Comune di residenza")} <span aria-hidden="true">*</span>
      </Label>
      <p id={hintId} className="text-base text-muted-foreground">
        {t(
          "Scrivi almeno 2 lettere del tuo comune (es. Bologna, Modena, Parma) e selezionalo dall'elenco.",
        )}
      </p>

      <div className="relative flex items-center">
        <MapPin
          className="pointer-events-none absolute left-3 size-4 text-muted-foreground"
          aria-hidden="true"
        />
        <Input
          id={id}
          name="municipality_search"
          type="text"
          role="combobox"
          aria-expanded={showListbox}
          aria-controls={showListbox ? listboxId : undefined}
          aria-autocomplete="list"
          aria-activedescendant={activeOptionId}
          aria-invalid={error ? "true" : "false"}
          aria-describedby={describedBy}
          autoComplete="off"
          spellCheck={false}
          maxLength={MAX_QUERY_LENGTH}
          enterKeyHint="search"
          required
          value={query}
          onChange={(e) => handleInputChange(e.target.value)}
          onKeyDown={handleKeyDown}
          onFocus={() => {
            if (results.length > 0 && !selected) {
              setIsOpen(true);
            }
          }}
          onBlur={() => {
            setIsOpen(false);
            setActiveIndex(-1);
            onBlur?.();
          }}
          placeholder={t("Inizia a digitare il nome del comune...")}
          className="h-12 pl-9 pr-10 text-base"
        />
        {isSearching && (
          <Loader2
            className="pointer-events-none absolute right-3 size-4 animate-spin text-muted-foreground"
            aria-hidden="true"
          />
        )}
      </div>

      {showListbox && (
        <ul
          id={listboxId}
          role="listbox"
          aria-label={t("Comuni suggeriti")}
          className="z-20 max-h-64 overflow-y-auto rounded-lg border border-border bg-popover p-1 shadow-md"
        >
          {results.map((item, idx) => {
            const isActive = idx === activeIndex;
            const isSelected = selected?.istat_code === item.istat_code;
            return (
              <li
                key={item.istat_code}
                id={`${listboxId}-opt-${idx}`}
                role="option"
                aria-selected={isSelected}
                // Keep the focus in the input. Select on click, which assistive tech also sends.
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => handleSelect(item)}
                onMouseEnter={() => setActiveIndex(idx)}
                className={`flex cursor-pointer items-center justify-between rounded-md px-3 py-2.5 text-base ${
                  isActive ? "bg-accent text-accent-foreground" : "text-popover-foreground"
                }`}
              >
                <span>
                  <strong className="font-semibold">{item.name}</strong>{" "}
                  <span className="text-muted-foreground">
                    ({item.province}) — CAP {item.cap}
                  </span>
                </span>
                {isSelected && <Check className="size-4 text-brand" aria-hidden="true" />}
              </li>
            );
          })}
        </ul>
      )}

      {showEmptyOrError && (
        <div
          role={searchError ? "alert" : "status"}
          className={`rounded-lg border px-3 py-2.5 text-base ${
            searchError
              ? "border-destructive/40 bg-destructive/10 text-destructive"
              : "border-border bg-muted/40 text-muted-foreground"
          }`}
        >
          {searchError
            ? message(searchError)
            : t('Nessun comune trovato per "{query}". Controlla il nome inserito.', {
                query: trimmedQuery,
              })}
        </div>
      )}

      <div role="status" aria-live="polite" className="sr-only">
        {isSearching
          ? t("Ricerca comuni in corso")
          : showListbox
            ? t("{n} comuni disponibili. Usa le frecce per scegliere.", { n: results.length })
            : ""}
      </div>

      {selected && (
        <p className="text-base font-medium text-brand">
          {t("Comune selezionato")}: {selected.name} ({selected.province}), CAP {selected.cap}.
        </p>
      )}

      {error && (
        <p id={errorId} className="text-base font-medium text-destructive">
          {message(error)}
        </p>
      )}
    </div>
  );
}
