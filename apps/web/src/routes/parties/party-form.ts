import type { Emirate } from "@/routes/parties/queries";

export const EMPTY_PARTY = {
  customer: true,
  supplier: false,
  kind: "company" as "company" | "individual",
  en: "",
  ar: "",
  trn: "",
  phone: "",
  whatsapp: "",
  email: "",
  line1: "",
  city: "",
  emirate: "" as Emirate | "",
};

export type PartyForm = typeof EMPTY_PARTY;

/** What the form says is wrong before it is sent, as translation keys per field. */
export function partyFormErrors(form: PartyForm): Partial<Record<keyof PartyForm, string>> {
  const errors: Partial<Record<keyof PartyForm, string>> = {};
  if (!form.customer && !form.supplier) errors.customer = "parties.errors.noRole";
  if (!form.en.trim()) errors.en = "parties.errors.required";
  if (!form.ar.trim()) errors.ar = "parties.errors.required";
  if (form.trn && !/^\d{15}$/.test(form.trn)) errors.trn = "parties.errors.trn";
  if (form.line1.trim() && !form.emirate) errors.emirate = "parties.errors.emirate";
  if (form.email.trim() && !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(form.email.trim())) {
    errors.email = "parties.errors.email";
  }
  if (form.phone.trim().length > 30) errors.phone = "parties.errors.tooLong";
  if (form.whatsapp.trim().length > 30) errors.whatsapp = "parties.errors.tooLong";
  return errors;
}

/** The API's names for the fields of a party, as the form calls them. */
export const PARTY_FIELD_OF: Record<string, keyof PartyForm> = {
  name_en: "en",
  name_ar: "ar",
  kind: "kind",
  trn: "trn",
  phone: "phone",
  whatsapp: "whatsapp",
  email: "email",
  line1: "line1",
  city: "city",
  emirate: "emirate",
};
