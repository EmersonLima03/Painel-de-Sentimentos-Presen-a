/**
 * Camada única de apresentação pedagógica (Módulo 1 — UX only).
 * Não altera event_type, thresholds nem cálculos — só nomes e agrupamento visual.
 */

export type PedagogicalLayer = "observed" | "derived";

export type CategoryId =
  | "phone"
  | "eyes"
  | "head_down"
  | "face_covered"
  | "low_attention";

/** Labels pedagógicos por category_id (Relatórios / cards). */
export const CATEGORY_PEDAGOGICAL: Record<
  CategoryId,
  { label: string; subtitle?: string; layer: PedagogicalLayer }
> = {
  phone: {
    label: "Possível uso de celular",
    subtitle: "Sinal visual observado",
    layer: "observed",
  },
  eyes: {
    label: "Olhos fechados / parcialmente fechados",
    subtitle: "Sinal visual observado",
    layer: "observed",
  },
  head_down: {
    label: "Cabeça baixa / apoiada",
    subtitle: "Sinal visual observado",
    layer: "observed",
  },
  face_covered: {
    label: "Rosto parcialmente coberto",
    subtitle: "Leitura visual limitada",
    layer: "observed",
  },
  low_attention: {
    label: "Baixa atenção visual",
    subtitle:
      "Indicador gerado quando a atenção visual permanece baixa por um período prolongado",
    layer: "derived",
  },
};

/** Labels pedagógicos por event_type / signal_key. */
export const EVENT_PEDAGOGICAL: Record<string, { label: string; subtitle?: string; layer: PedagogicalLayer }> = {
  possible_phone_interaction: {
    label: "Possível uso de celular",
    layer: "observed",
  },
  probable_phone_interaction: {
    label: "Uso de celular",
    subtitle: "Sinal visual mais consistente",
    layer: "observed",
  },
  possible_drowsiness: {
    label: "Olhos parcialmente fechados",
    layer: "observed",
  },
  probable_drowsiness: {
    label: "Olhos fechados por período prolongado",
    layer: "observed",
  },
  head_down_persistent: {
    label: "Cabeça baixa / apoiada",
    layer: "observed",
  },
  face_occluded_persistent: {
    label: "Rosto parcialmente coberto",
    subtitle: "Leitura visual limitada",
    layer: "observed",
  },
  low_visual_attention: {
    label: "Baixa atenção visual",
    subtitle:
      "Indicador baseado nos sinais visuais observados durante a aula. Pode estar associado a diferentes sinais e não representa, por si só, diagnóstico ou aprendizagem.",
    layer: "derived",
  },
};

export const OBSERVED_CATEGORY_ORDER: CategoryId[] = [
  "eyes",
  "phone",
  "head_down",
  "face_covered",
];

export const DERIVED_CATEGORY_ORDER: CategoryId[] = ["low_attention"];

export function pedagogicalCategoryLabel(categoryId: string, fallback?: string): string {
  const meta = CATEGORY_PEDAGOGICAL[categoryId as CategoryId];
  return meta?.label || fallback || categoryId;
}

export function pedagogicalCategorySubtitle(categoryId: string): string | undefined {
  return CATEGORY_PEDAGOGICAL[categoryId as CategoryId]?.subtitle;
}

export function pedagogicalEventLabel(eventType: string | undefined, fallback?: string): string {
  if (!eventType) return fallback || "Ocorrência observada";
  const meta = EVENT_PEDAGOGICAL[eventType];
  return meta?.label || fallback || eventType;
}

export function pedagogicalEventSubtitle(eventType: string | undefined): string | undefined {
  if (!eventType) return undefined;
  return EVENT_PEDAGOGICAL[eventType]?.subtitle;
}

export function isDerivedCategory(categoryId: string): boolean {
  return CATEGORY_PEDAGOGICAL[categoryId as CategoryId]?.layer === "derived";
}

export function isDerivedEvent(eventType: string | undefined): boolean {
  if (!eventType) return false;
  return EVENT_PEDAGOGICAL[eventType]?.layer === "derived";
}
