import type { ReactNode } from "react";
import { ArrowLeft, ArrowRight } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useTranslator } from "@/lib/i18n/context";

/**
 * The box around a step. On phones it fills the page, so that the buttons stay at the bottom. No
 * overflow-hidden here: it would detach them from the screen.
 */
export const FORM_PANEL_CLASS =
  "flex flex-1 flex-col bg-card sm:flex-none sm:rounded-2xl sm:border-2 sm:border-border sm:px-6 sm:pt-6 sm:shadow-sm";

interface FormActionsProps {
  submitLabel: string;
  submitIcon?: ReactNode;
  /** Without it there is no "Indietro" button. */
  onBack?: () => void;
  disabled?: boolean;
}

/**
 * The buttons of a step, always in view at the bottom of the screen. Its form must fill the
 * page on phones and no parent may clip it. `data-form-actions` keeps focused fields out from
 * under it (globals.css).
 */
export function FormActions({
  submitLabel,
  submitIcon = <ArrowRight className="size-5" aria-hidden="true" />,
  onBack,
  disabled = false,
}: FormActionsProps) {
  const { t } = useTranslator();
  return (
    <div
      data-form-actions
      className="sticky bottom-0 z-10 -mx-4 mt-auto flex gap-3 border-t border-border bg-card px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:-mx-6 sm:justify-between sm:rounded-b-2xl sm:px-6"
    >
      {onBack && (
        <Button
          type="button"
          variant="outline"
          onClick={onBack}
          disabled={disabled}
          className="min-h-14 border-2 border-brand px-4 text-lg font-bold text-brand hover:bg-accent hover:text-brand sm:px-6"
        >
          <ArrowLeft className="hidden size-5 sm:block" aria-hidden="true" />
          {t("Indietro")}
        </Button>
      )}
      <Button
        type="submit"
        disabled={disabled}
        className="h-auto min-h-14 min-w-0 flex-1 shrink px-3 text-xl font-bold whitespace-normal sm:ml-auto sm:flex-none sm:px-10"
      >
        {submitLabel}
        {submitIcon}
      </Button>
    </div>
  );
}
