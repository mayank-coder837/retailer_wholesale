import { parseScaled } from "@/routes/pos/pos-math";

/** The fields of an employee as typed: every one is text until it is checked and sent. */
export type EmployeeFields = {
  code: string;
  nameEn: string;
  nameAr: string;
  jobTitle: string;
  department: string;
  nationality: string;
  phone: string;
  email: string;
  joinDate: string;
  basic: string;
  housing: string;
  transport: string;
  other: string;
  personCode: string;
  routingCode: string;
  iban: string;
};

export const EMPTY_FIELDS: EmployeeFields = {
  code: "",
  nameEn: "",
  nameAr: "",
  jobTitle: "",
  department: "",
  nationality: "",
  phone: "",
  email: "",
  joinDate: "",
  basic: "",
  housing: "",
  transport: "",
  other: "",
  personCode: "",
  routingCode: "",
  iban: "",
};

export const MONEY_KEYS = ["basic", "housing", "transport", "other"] as const;

/** An amount typed in the form as the API takes it: "" is 0, up to 4 decimals. */
export function amount(text: string): string | null {
  const t = text.trim();
  if (t === "") return "0";
  return parseScaled(t, 4) === null ? null : t;
}

export function fieldsValid(f: EmployeeFields, creating: boolean): boolean {
  return (
    (!creating || f.code.trim() !== "") &&
    f.nameEn.trim() !== "" &&
    f.nameAr.trim() !== "" &&
    f.joinDate !== "" &&
    MONEY_KEYS.every((k) => amount(f[k]) !== null) &&
    (f.personCode === "" || /^\d+$/.test(f.personCode)) &&
    (f.routingCode === "" || /^\d+$/.test(f.routingCode)) &&
    (f.iban === "" || /^[A-Za-z]{2}\d{2}[A-Za-z0-9]{10,30}$/.test(f.iban.replace(/\s/g, "")))
  );
}
