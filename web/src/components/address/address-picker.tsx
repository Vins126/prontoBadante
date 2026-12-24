"use client";

import {
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
  type RefObject,
} from "react";
import { Check, LocateFixed, MapPin, Search, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, toApiError, unwrap } from "@/lib/api/client";
import { useTranslator } from "@/lib/i18n/context";

import {
  MAX_HOUSE_NUMBER_LENGTH,
  formatPlace,
  placeFromSuggestion,
  type AddressOut,
  type Place,
} from "./address";

interface AddressPickerProps {
  /** Id of the text box, in both modes: the page's label and focus handling point to it. */
  inputId: string;
  inputRef?: RefObject<HTMLInputElement | null>;
  value: Place;
  onChange: (place: Place) => void;
  hintId: string;
  invalid?: boolean;
  errorId?: string;
  /** Label and hint of the street box, when the page does not show them itself. */
  heading?: ReactNode;
  /** Says when the browser's position is the right one ("solo se sei a casa di..."). */
  positionHint: string;
  /** The municipality-only field, for streets the map does not know. */
  municipalityField: ReactNode;
}

interface Suggestions {
  query: string;
  items: AddressOut[];
  error: string | null;
}

type PositionState = { status: "idle" | "searching" } | { status: "failed"; message: string };

const DEBOUNCE_MS = 300;
const MIN_QUERY_LENGTH = 3;
const MAX_QUERY_LENGTH = 200;
const POSITION_TIMEOUT_MS = 15_000;
const UNAVAILABLE = "La ricerca per via non è disponibile in questo momento. Scegli il comune.";

function currentPosition(): Promise<GeolocationPosition> {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error("geolocation not supported"));
      return;
    }
    navigator.geolocation.getCurrentPosition(resolve, reject, {
      enableHighAccuracy: true,
      timeout: POSITION_TIMEOUT_MS,
    });
  });
}

export function AddressPicker({
  inputId,
  inputRef,
  value,
  onChange,
  hintId,
  invalid = false,
  errorId,
  heading,
  positionHint,
  municipalityField,
}: AddressPickerProps) {
  const { t, message } = useTranslator();
  const listboxId = useId();
  const houseNumberId = useId();
  const positionHintId = useId();
  const houseNumberRef = useRef<HTMLInputElement>(null);
  const [townOnly, setTownOnly] = useState(value.municipality !== null && value.address === null);
  const [notice, setNotice] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  // The last finished search. It counts only while it matches the text in the box.
  const [search, setSearch] = useState<Suggestions | null>(null);
  const [nearby, setNearby] = useState<AddressOut[] | null>(null);
  const [position, setPosition] = useState<PositionState>({ status: "idle" });
  const [activeIndex, setActiveIndex] = useState(0);
  const [isDismissed, setIsDismissed] = useState(false);
  // Leaving the street search (or the page) cancels an answer that is still on its way.
  const positionRequest = useRef(0);
  useEffect(
    () => () => {
      positionRequest.current += 1;
    },
    [],
  );

  const trimmedQuery = query.trim();
  const shouldSearch = !townOnly && trimmedQuery.length >= MIN_QUERY_LENGTH;

  function showTownOnly(reason: string | null) {
    positionRequest.current += 1;
    setPosition({ status: "idle" });
    setNearby(null);
    setNotice(reason);
    setTownOnly(true);
  }

  useEffect(() => {
    if (!shouldSearch) return;
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      let result: Suggestions;
      try {
        const items = unwrap(
          await api.POST("/reference/addresses/search", {
            body: { query: trimmedQuery },
            signal: controller.signal,
          }),
        );
        result = { query: trimmedQuery, items, error: null };
      } catch (err: unknown) {
        if (controller.signal.aborted) return;
        const error = toApiError(err);
        if (error.status === 503) {
          showTownOnly(UNAVAILABLE);
          return;
        }
        result = { query: trimmedQuery, items: [], error: error.message };
      }
      if (controller.signal.aborted) return;
      setSearch(result);
      setActiveIndex(0);
      setIsDismissed(false);
    }, DEBOUNCE_MS);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [trimmedQuery, shouldSearch]);

  const current = shouldSearch && search?.query === trimmedQuery ? search : null;
  const options = nearby ?? current?.items ?? [];
  const isOpen = options.length > 0 && !isDismissed;

  function choose(item: AddressOut) {
    onChange(placeFromSuggestion(item));
    setQuery("");
    setSearch(null);
    setNearby(null);
    window.setTimeout(() => houseNumberRef.current?.focus(), 0);
  }

  function changeAddress() {
    onChange({ municipality: null, address: null });
    window.setTimeout(() => document.getElementById(inputId)?.focus(), 0);
  }

  function switchMode(toTownOnly: boolean) {
    onChange({ municipality: null, address: null });
    setQuery("");
    if (toTownOnly) {
      showTownOnly(null);
    } else {
      setNotice(null);
      setTownOnly(false);
    }
    window.setTimeout(() => document.getElementById(inputId)?.focus(), 0);
  }

  async function searchNearby() {
    const request = ++positionRequest.current;
    const isStale = () => request !== positionRequest.current;
    setQuery("");
    setNearby(null);
    setPosition({ status: "searching" });
    let coords: GeolocationCoordinates;
    try {
      ({ coords } = await currentPosition());
    } catch {
      if (isStale()) return;
      setPosition({
        status: "failed",
        message:
          "Non riusciamo a leggere la tua posizione: il browser non l'ha permesso o non la trova. Scrivi la via qui sopra.",
      });
      return;
    }
    if (isStale()) return;
    try {
      const items = unwrap(
        await api.POST("/reference/addresses/nearby", {
          body: { lat: coords.latitude, lon: coords.longitude },
        }),
      );
      if (isStale()) return;
      if (items.length === 0) {
        setPosition({
          status: "failed",
          message: "Non troviamo una via vicino a te. Scrivila qui sopra.",
        });
        return;
      }
      setPosition({ status: "idle" });
      setNearby(items);
      setActiveIndex(0);
      setIsDismissed(false);
      window.setTimeout(() => document.getElementById(inputId)?.focus(), 0);
    } catch (err: unknown) {
      if (isStale()) return;
      const error = toApiError(err);
      if (error.status === 503) showTownOnly(UNAVAILABLE);
      else setPosition({ status: "failed", message: error.message });
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.nativeEvent.isComposing || options.length === 0) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      setIsDismissed(false);
      const move = event.key === "ArrowDown" ? 1 : options.length - 1;
      setActiveIndex((prev) => (prev + move) % options.length);
    } else if (event.key === "Enter" && isOpen) {
      event.preventDefault();
      choose(options[activeIndex]);
    } else if (event.key === "Escape" && isOpen) {
      event.preventDefault();
      setIsDismissed(true);
    }
  }

  if (townOnly) {
    return (
      <div className="flex flex-col gap-4">
        {notice && (
          <p role="status" className="rounded-lg border bg-muted/40 px-4 py-3 text-base">
            {message(notice)}
          </p>
        )}
        {municipalityField}
        <Button
          type="button"
          variant="link"
          onClick={() => switchMode(false)}
          className="h-auto min-h-12 self-start px-0 text-left text-base whitespace-normal underline"
        >
          {t("Cerca invece la via")}
        </Button>
      </div>
    );
  }

  const { municipality, address } = value;
  if (municipality && address) {
    return (
      <div className="flex flex-col gap-4 rounded-xl border-2 border-brand bg-accent/60 px-4 py-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-3">
            <Check className="size-6 shrink-0 text-brand" aria-hidden="true" />
            <div className="min-w-0">
              <p className="text-base font-bold text-brand">{t("Indirizzo selezionato")}</p>
              <p className="text-lg font-bold wrap-anywhere text-foreground">
                {formatPlace(value)}
              </p>
            </div>
          </div>
          <Button
            type="button"
            variant="outline"
            onClick={changeAddress}
            className="min-h-12 px-4 text-base font-bold"
          >
            <X className="size-5" aria-hidden="true" />
            {t("Cambia indirizzo")}
          </Button>
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor={houseNumberId} className="text-base font-bold">
            {t("Numero civico")}{" "}
            <span className="font-normal">{t("(se non c'è, lascia vuoto)")}</span>
          </label>
          <Input
            ref={houseNumberRef}
            id={houseNumberId}
            type="text"
            autoComplete="off"
            maxLength={MAX_HOUSE_NUMBER_LENGTH}
            value={address.house_number ?? ""}
            onChange={(e) =>
              onChange({
                municipality,
                address: { ...address, house_number: e.target.value.replace(/\0/g, "") },
              })
            }
            className="min-h-14 max-w-40 bg-background text-lg"
          />
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      {heading}
      <div className="relative">
        <Search
          className="pointer-events-none absolute top-1/2 left-3.5 size-5 -translate-y-1/2 text-muted-foreground"
          aria-hidden="true"
        />
        <Input
          ref={inputRef}
          id={inputId}
          name="address_search"
          type="text"
          role="combobox"
          autoComplete="off"
          spellCheck={false}
          maxLength={MAX_QUERY_LENGTH}
          enterKeyHint="search"
          aria-autocomplete="list"
          aria-expanded={isOpen}
          aria-controls={isOpen ? listboxId : undefined}
          aria-activedescendant={isOpen ? `${listboxId}-${activeIndex}` : undefined}
          aria-invalid={invalid}
          aria-describedby={invalid && errorId ? `${hintId} ${errorId}` : hintId}
          placeholder={t("Es. via Roma 5, Parma")}
          value={query}
          onChange={(e) => {
            setNearby(null);
            setPosition({ status: "idle" });
            positionRequest.current += 1;
            setQuery(e.target.value.replace(/\0/g, ""));
          }}
          onKeyDown={handleKeyDown}
          className="min-h-14 pr-4 pl-11 text-lg"
        />
      </div>

      {current?.error && (
        <p role="alert" className="text-base font-medium text-destructive">
          {message(current.error)}
        </p>
      )}

      {nearby && (
        <p className="text-base font-bold">{t("Sei vicino a uno di questi indirizzi?")}</p>
      )}
      {isOpen && (
        <ul
          id={listboxId}
          role="listbox"
          aria-label={t("Indirizzi trovati")}
          className="divide-y divide-border overflow-hidden rounded-xl border-2 border-input bg-card shadow-sm"
        >
          {options.map((item, index) => (
            <li
              key={`${item.municipality.istat_code}-${item.street}-${item.house_number}`}
              id={`${listboxId}-${index}`}
              role="option"
              aria-selected={index === activeIndex}
              // Keep the focus in the box. Select on click, which assistive tech also sends.
              onMouseDown={(e) => e.preventDefault()}
              onMouseEnter={() => setActiveIndex(index)}
              onClick={() => choose(item)}
              className={`flex min-h-14 cursor-pointer items-center gap-3 px-4 py-3 text-lg ${
                index === activeIndex ? "bg-accent font-bold" : ""
              }`}
            >
              <MapPin className="size-5 shrink-0 text-brand" aria-hidden="true" />
              <span className="min-w-0 wrap-anywhere">
                {formatPlace(placeFromSuggestion(item))}
              </span>
            </li>
          ))}
        </ul>
      )}

      <p role="status" className="text-base text-muted-foreground empty:hidden">
        {position.status === "searching"
          ? t("Cerco la tua posizione...")
          : shouldSearch && !current
            ? t("Cerco la via...")
            : current && !current.error && current.items.length === 0
              ? t("Nessuna via trovata. Scrivi anche il comune, per esempio: via Emilia, Modena.")
              : ""}
      </p>
      {position.status === "failed" && (
        <p role="alert" className="text-base font-medium text-destructive">
          {message(position.message)}
        </p>
      )}

      <div className="flex flex-col items-start gap-1">
        <Button
          type="button"
          variant="outline"
          disabled={position.status === "searching"}
          onClick={() => void searchNearby()}
          aria-describedby={positionHintId}
          className="h-auto min-h-12 py-2 whitespace-normal px-4 text-base font-bold"
        >
          <LocateFixed className="size-5" aria-hidden="true" />
          {t("Usa la mia posizione")}
        </Button>
        <p id={positionHintId} className="text-base text-muted-foreground">
          {positionHint}
        </p>
      </div>
      <Button
        type="button"
        variant="link"
        onClick={() => switchMode(true)}
        className="h-auto min-h-12 self-start px-0 text-left text-base whitespace-normal underline"
      >
        {t("Non trovo la via: scelgo solo il comune")}
      </Button>

      <p className="text-base text-muted-foreground">
        {t("Vie di")}{" "}
        <a
          href="https://www.openstreetmap.org/copyright"
          target="_blank"
          rel="noreferrer"
          className="underline"
        >
          OpenStreetMap
        </a>
      </p>
    </div>
  );
}
