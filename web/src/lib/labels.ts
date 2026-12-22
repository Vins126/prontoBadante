/** Italian UI labels for API enums. Keep in sync with api/app/models/enums.py. */
import type { components } from "./api/schema";

export type RequestStatus = components["schemas"]["CareRequestSummary"]["status"];
type Role = components["schemas"]["MeOut"]["role"];

export const requestStatusLabel: Record<RequestStatus, string> = {
  submitted: "Ricevuta",
  in_review: "In lavorazione",
  matching: "Ricerca in corso",
  proposed: "Proposta pronta",
  outcome_sent: "Proposta inviata",
  placed: "Badante trovata",
  closed: "Chiusa",
  cancelled: "Annullata",
};

export const roleLabel: Record<Role, string> = {
  admin: "Amministratore",
  operator: "Operatore",
  caregiver: "Badante",
};
