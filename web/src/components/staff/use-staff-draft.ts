"use client";

import { useState } from "react";

import { readStaffDraft, staffDraftKey, writeStaffDraft } from "./drafts";
import { useStaffUser } from "./staff-shell";

/**
 * `useState` that survives a page reload in this tab. Setting `undefined` forgets the draft and
 * goes back to `initial`. Outside `StaffShell` (no signed-in user) nothing is stored.
 */
export function useStaffDraft<T>(
  key: string,
  initial: T,
  isValid: (value: unknown) => value is T,
): [T, (value: T | undefined) => void] {
  const user = useStaffUser();
  const storageKey = user ? staffDraftKey(user.id, key) : null;
  const [value, setValue] = useState<T | undefined>(() => readStaffDraft(storageKey, isValid));

  function set(next: T | undefined) {
    setValue(next);
    writeStaffDraft(storageKey, next);
  }

  return [value === undefined ? initial : value, set];
}
