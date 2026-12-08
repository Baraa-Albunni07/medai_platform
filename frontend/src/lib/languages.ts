// Languages of the P1 explanations and the fixed texts of the patient handout.
// The explanation itself is written and checked in German, then translated by
// the model and checked again (P1 module). The texts below are fixed: written
// by the developer, not by the model, and not certified translations.

export type LanguageCode = "de" | "en" | "tr" | "ar" | "uk";

type Flag = "high" | "low" | "normal" | "none";

type HandoutTexts = {
  heading: string;
  patientLine: (name: string, birth: string) => string;
  values: string;
  columns: [string, string, string, string];
  flags: Record<Flag, string>;
  below: string; // replaces "unter " in a range ("unter 200 mg/dL")
  above: string; // replaces "über "
  labNote: string;
  aiNote: (model: string, checker: string, date: string) => string;
  prototype: string;
};

export type Language = {
  code: LanguageCode;
  /** Name in the language itself, for the selection. */
  label: string;
  /** Name in German, for the doctor. */
  nameDe: string;
  rtl: boolean;
  handout: HandoutTexts;
};

export const LANGUAGES: Language[] = [
  {
    code: "de",
    label: "Deutsch",
    nameDe: "Deutsch",
    rtl: false,
    handout: {
      heading: "Ihr Laborbefund, einfach erklärt",
      patientLine: (name, birth) => `für ${name}, geb. ${birth}`,
      values: "Ihre Werte",
      columns: ["Wert", "Ihr Ergebnis", "Referenzbereich", "Einordnung"],
      flags: {
        high: "höher als der Referenzbereich",
        low: "niedriger als der Referenzbereich",
        normal: "im Referenzbereich",
        none: "keine Bewertung",
      },
      below: "unter ",
      above: "über ",
      labNote:
        "Jedes Labor nutzt eigene Referenzbereiche. Ein Wert außerhalb des Bereichs bedeutet nicht automatisch, dass etwas nicht in Ordnung ist.",
      aiNote: (model, checker, date) =>
        `Diese Erklärung wurde mit Hilfe eines KI-Sprachmodells (${model}) in einfacher Sprache formuliert und von ${checker} am ${date} geprüft und freigegeben. Sie ersetzt nicht das Gespräch mit Ihrer Ärztin oder Ihrem Arzt.`,
      prototype: "MedAI · Forschungsprototyp mit synthetischen Daten, kein Medizinprodukt.",
    },
  },
  {
    code: "en",
    label: "English",
    nameDe: "Englisch",
    rtl: false,
    handout: {
      heading: "Your laboratory report, explained simply",
      patientLine: (name, birth) => `for ${name}, born ${birth}`,
      values: "Your values",
      columns: ["Test", "Your result", "Reference range", "Assessment"],
      flags: {
        high: "higher than the reference range",
        low: "lower than the reference range",
        normal: "within the reference range",
        none: "no assessment",
      },
      below: "below ",
      above: "above ",
      labNote:
        "Every laboratory uses its own reference ranges. A value outside the range does not automatically mean that something is wrong.",
      aiNote: (model, checker, date) =>
        `This explanation was written in plain language with the help of an AI language model (${model}) and checked and released by ${checker} on ${date}. It does not replace a conversation with your doctor.`,
      prototype: "MedAI · research prototype with synthetic data, not a medical device.",
    },
  },
  {
    code: "tr",
    label: "Türkçe",
    nameDe: "Türkisch",
    rtl: false,
    handout: {
      heading: "Laboratuvar sonucunuz, basitçe açıklandı",
      patientLine: (name, birth) => `${name} için, doğum tarihi ${birth}`,
      values: "Değerleriniz",
      columns: ["Test", "Sonucunuz", "Referans aralığı", "Değerlendirme"],
      flags: {
        high: "referans aralığının üzerinde",
        low: "referans aralığının altında",
        normal: "referans aralığında",
        none: "değerlendirme yok",
      },
      below: "< ",
      above: "> ",
      labNote:
        "Her laboratuvar kendi referans aralıklarını kullanır. Aralığın dışındaki bir değer, otomatik olarak bir sorun olduğu anlamına gelmez.",
      aiNote: (model, checker, date) =>
        `Bu açıklama bir yapay zekâ dil modeli (${model}) yardımıyla basit bir dille yazılmış ve ${checker} tarafından ${date} tarihinde kontrol edilip onaylanmıştır. Doktorunuzla yapacağınız görüşmenin yerini tutmaz.`,
      prototype: "MedAI · sentetik verilerle araştırma prototipi, tıbbi cihaz değildir.",
    },
  },
  {
    code: "ar",
    label: "العربية",
    nameDe: "Arabisch",
    rtl: true,
    handout: {
      heading: "نتيجة تحليلك المخبري بشرح مبسط",
      patientLine: (name, birth) => `للمريض/ة ${name}، تاريخ الميلاد ${birth}`,
      values: "قيمك",
      columns: ["التحليل", "نتيجتك", "النطاق المرجعي", "التقييم"],
      flags: {
        high: "أعلى من النطاق المرجعي",
        low: "أقل من النطاق المرجعي",
        normal: "ضمن النطاق المرجعي",
        none: "لا يوجد تقييم",
      },
      below: "أقل من ",
      above: "أكثر من ",
      labNote: "يستخدم كل مختبر نطاقات مرجعية خاصة به. القيمة خارج النطاق لا تعني بالضرورة وجود مشكلة.",
      aiNote: (model, checker, date) =>
        `كُتب هذا الشرح بلغة مبسطة بمساعدة نموذج لغوي للذكاء الاصطناعي (${model})، وراجعه واعتمده ${checker} بتاريخ ${date}. لا يغني هذا الشرح عن التحدث مع طبيبك.`,
      prototype: "MedAI · نموذج بحثي أولي ببيانات اصطناعية، وليس جهازًا طبيًا.",
    },
  },
  {
    code: "uk",
    label: "Українська",
    nameDe: "Ukrainisch",
    rtl: false,
    handout: {
      heading: "Ваш лабораторний аналіз — простими словами",
      patientLine: (name, birth) => `для ${name}, дата народження ${birth}`,
      values: "Ваші показники",
      columns: ["Показник", "Ваш результат", "Референтний діапазон", "Оцінка"],
      flags: {
        high: "вище референтного діапазону",
        low: "нижче референтного діапазону",
        normal: "у межах референтного діапазону",
        none: "без оцінки",
      },
      below: "менше ",
      above: "більше ",
      labNote:
        "Кожна лабораторія використовує власні референтні діапазони. Значення поза діапазоном не обов'язково означає, що щось не так.",
      aiNote: (model, checker, date) =>
        `Це пояснення написано простою мовою за допомогою мовної моделі штучного інтелекту (${model}), перевірено та схвалено: ${checker}, ${date}. Воно не замінює розмову з вашим лікарем.`,
      prototype: "MedAI · дослідницький прототип із синтетичними даними, не медичний виріб.",
    },
  },
];

export function languageOf(code: string | null | undefined): Language {
  return LANGUAGES.find((lang) => lang.code === code) ?? LANGUAGES[0];
}

/** "unter 200 mg/dL" -> "below 200 mg/dL" (ranges come from the module in German). */
export function localizedRange(range: string | null, lang: Language): string | null {
  if (!range) return null;
  if (range.startsWith("unter ")) return lang.handout.below + range.slice(6);
  if (range.startsWith("über ")) return lang.handout.above + range.slice(5);
  return range;
}
