"""Languages of the explanations, and what the checks look for in each.

German is the language the model explains in; every other language is a
translation of the checked German sentences (app.translate). For each
language this module holds

- the fixed opening and closing sentences (written by the developer, not by
  the model; not certified translations),
- the words that say "normal", "above", "below" or "outside", so a sentence
  can be checked against the computed flags of the values it cites,
- words that point to advice or diagnoses, which explanations must not
  contain,
- the script the text must be written in (a "translation" still in German
  or Latin letters for Arabic is rejected).

The word lists are deliberately strict. A sentence wrongly rejected costs a
retry; a sentence wrongly accepted could mislead a patient.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

LanguageCode = str  # "de", "en", "tr", "ar", "uk"


@dataclass(frozen=True)
class Language:
    code: str
    name_en: str  # for the translation prompt
    name_de: str  # for the UI
    rtl: bool
    says_normal: re.Pattern
    says_high: re.Pattern
    says_low: re.Pattern
    says_outside: re.Pattern
    advice: re.Pattern
    diagnosis: re.Pattern
    #: Phrases that contain a "normal" word but mean the opposite ("abnormal")
    not_normal: re.Pattern | None
    #: Characters the text must contain (its script), if not Latin
    script: re.Pattern | None
    opening_template: str  # {title} and {when}
    when_template: str  # {date}
    closing: str
    #: A reference limit such as "under 200" or "вище 50": it describes the
    #: range, not the value, and is removed before the flag words are checked
    range_phrase: re.Pattern | None = None

    def opening(self, title: str, effective: datetime | None) -> str:
        when = self.when_template.format(date=f"{effective:%d.%m.%Y}") if effective else ""
        return self.opening_template.format(title=title, when=when)


def _re(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.IGNORECASE)


GERMAN = Language(
    code="de",
    name_en="German",
    name_de="Deutsch",
    rtl=False,
    says_normal=_re(
        r"\b(im (referenz|norm)bereich|innerhalb des (referenz|norm)bereichs|normal(e|en|er|es)?|"
        r"unauffällig|in ordnung)\b"
    ),
    says_high=_re(
        r"(oberhalb|erhöht|zu hoch|über dem (referenz|norm)|höher als (der|die|das) (referenz|norm))"
    ),
    says_low=_re(
        r"(unterhalb|erniedrigt|zu niedrig|unter dem (referenz|norm)|"
        r"niedriger als (der|die|das) (referenz|norm))"
    ),
    says_outside=_re(r"(außerhalb|auffällig(?<!unauffällig)|abweich)"),
    advice=_re(
        r"(medikament|tablette|arznei|einnehm|dosis|dosier|therapie|behandl|diät|ernährung|"
        r"empfehl|\b(sollten|müssen) sie\b|\bsie (sollten|müssen)\b|"
        r"\b(essen|trinken|vermeiden|verzichten)\b)"
    ),
    diagnosis=_re(
        r"(diagnos|krankheit|erkrank|störung|insuffizienz|versagen|diabetes|zuckerkrankheit|"
        r"anämie|blutarmut|entzündung|infektion|krebs|tumor|\bhyper\w+|\bhypo\w+|"
        r"deutet (auf|darauf)|deuten (auf|darauf)|hinweis auf|spricht für|sprechen für|"
        r"ursache|liegt (das|es) (an|daran)|leiden)"
    ),
    # "normalen Wert" / "Normbereich" name the range; they are no judgement
    not_normal=_re(r"\bnormal(e|en|er|es)?\s+(wert|bereich|grenze)\w*"),
    script=None,
    opening_template="Hier ist eine Erklärung Ihres Laborbefunds „{title}“{when} in einfacher Sprache.",
    when_template=" vom {date}",
    closing=(
        "Bitte besprechen Sie diesen Befund mit Ihrer Ärztin oder Ihrem Arzt. "
        "Nur sie können die Werte im Zusammenhang mit Ihrer Gesundheit beurteilen."
    ),
)

ENGLISH = Language(
    code="en",
    name_en="English",
    name_de="Englisch",
    rtl=False,
    says_normal=_re(
        r"\b(within( the)?( normal| reference)? range|in the (normal |reference )?range|normal)\b"
    ),
    says_high=_re(r"\b(above|higher than|elevated|too high|high)\b"),
    range_phrase=_re(
        r"\b(under|over|below|above|less than|more than|greater than|at least|at most)\s+[0-9]"
    ),
    says_low=_re(r"\b(below|lower than|too low|low|decreased|reduced)\b"),
    says_outside=_re(r"\b(outside|abnormal|out of range)\b"),
    advice=_re(
        r"\b(medication|medicine|drug|tablet|pill|dose|therapy|treat|treatment|diet|should|must|"
        r"avoid|eat|drink)\b"
    ),
    diagnosis=_re(
        r"\b(diagnos\w*|disease|disorder|diabetes|an(a)?emia|inflammation|infection|cancer|tumou?r|"
        r"failure|insufficiency|indicates?|suggests?|caused by|cause|hyper\w+|hypo\w+)\b"
    ),
    # "the normal range" names the range; it is no judgement
    not_normal=_re(r"\bnormal\s+(range|level|value|limit)s?\b"),
    script=None,
    opening_template="Here is a plain-language explanation of your laboratory report “{title}”{when}.",
    when_template=" from {date}",
    closing=(
        "Please discuss this report with your doctor. "
        "Only your doctor can judge the values in the context of your health."
    ),
)

TURKISH = Language(
    code="tr",
    name_en="Turkish",
    name_de="Türkisch",
    rtl=False,
    says_normal=_re(
        r"(\bnormal\b|referans aralığında|aralığının içinde|aralığı içinde|aralık içinde)"
    ),
    says_high=_re(r"(yüksek|üzerinde|üstünde|fazla)"),
    # Limits: "200 mg/dL'nin altında" (word after the number) or "altı 150 mg/dL"
    range_phrase=_re(
        r"([0-9]+([.,][0-9]+)?\s*\S*\s*(altı|altında|üstü|üstünde|üzeri|üzerinde|az|fazla|düşük|yüksek|aşağı)\b"
        r"|\b(altı|üstü|üzeri|en az|en fazla)\s+[0-9])"
    ),
    says_low=_re(r"(düşük|altında|\baz\b)"),
    says_outside=_re(r"(dışında|anormal)"),
    advice=_re(r"(ilaç|tablet|\bdoz|tedavi|diyet|kaçın|meli\b|malı\b|melisiniz|malısınız)"),
    diagnosis=_re(
        r"(teşhis|\btanı|hastalı|diyabet|şeker hastalığı|anemi|kansızlık|iltihap|enfeksiyon|"
        r"kanser|tümör|yetmezli|işaret eder|gösterir ki|nedeni)"
    ),
    # "normal değer" / "normal aralık" name the range; they are no judgement
    not_normal=_re(r"normal\s+(değer|aralı|seviye|sınır)\w*"),
    script=None,
    opening_template="{when}“{title}” laboratuvar sonucunuzun basit bir dille açıklaması aşağıdadır.",
    when_template="{date} tarihli ",
    closing=(
        "Lütfen bu sonucu doktorunuzla konuşun. "
        "Değerleri sağlığınız açısından yalnızca doktorunuz değerlendirebilir."
    ),
)

ARABIC = Language(
    code="ar",
    name_en="Arabic (Modern Standard Arabic)",
    name_de="Arabisch",
    rtl=True,
    says_normal=_re(r"(ضمن|طبيعي|المعدل الطبيعي)"),
    says_high=_re(r"(أعلى|مرتفع|فوق)"),
    range_phrase=_re(r"(أقل من|أعلى من|يقل عن|يزيد عن|أكثر من|فوق|تحت)\s*[0-9]"),
    says_low=_re(r"(أقل|منخفض|تحت)"),
    says_outside=_re(r"(خارج|غير طبيعي)"),
    advice=_re(r"(دواء|أدوية|حبوب|جرعة|علاج|حمية|يجب|تجنب|ينبغي)"),
    diagnosis=_re(r"(تشخيص|مرض|سكري|فقر الدم|التهاب|عدوى|سرطان|ورم|قصور|فشل|يشير إلى|يدل على|سبب)"),
    # "abnormal", and names of the range ("the normal range", "the normal level")
    not_normal=_re(
        r"(غير طبيعي|النطاق الطبيعي|المعدل الطبيعي|الحد الطبيعي|المستوى الطبيعي|القيمة الطبيعية)"
    ),
    script=re.compile(r"[؀-ۿ]"),
    opening_template="فيما يلي شرح مبسط لتقرير المختبر الخاص بك «{title}»{when}.",
    when_template=" بتاريخ {date}",
    closing="يرجى مناقشة هذا التقرير مع طبيبك. وحده الطبيب يستطيع تقييم هذه القيم في سياق صحتك.",
)

UKRAINIAN = Language(
    code="uk",
    name_en="Ukrainian",
    name_de="Ukrainisch",
    rtl=False,
    says_normal=_re(r"(в межах|у межах|норм)"),
    says_high=_re(r"(вище|підвищен|перевищ|високий|висок)"),
    range_phrase=_re(r"(вище|нижче|під|понад|над|менше|більше|до|від)\s*[0-9]"),
    says_low=_re(r"(нижче|знижен|низьк)"),
    says_outside=_re(r"(поза межами|відхилен)"),
    advice=_re(r"(ліки|таблет|доз|терапі|лікуван|дієт|слід|потрібно|уникайте|варто)"),
    diagnosis=_re(
        r"(діагноз|хвороб|захворюван|діабет|анемі|запален|інфекці|\bрак|пухлин|недостатн|"
        r"вказує на|свідчить|причин)"
    ),
    # "нормальний діапазон" names the range ("normal range"); it is no judgement
    not_normal=_re(
        r"(ненорм\w*|не в межах|не у межах|нормальн\w*\s+(діапазон|рівень|значен|меж)\w*"
        r"|(вище|нижче|поза)\s+(за\s+)?норм\w*|(при\s+)?норм[аіиу]\s*[0-9])"
    ),
    script=re.compile(r"[Ѐ-ӿ]"),
    opening_template="Ось пояснення вашого лабораторного аналізу «{title}»{when} простою мовою.",
    when_template=" від {date}",
    closing=(
        "Будь ласка, обговоріть цей результат зі своїм лікарем. "
        "Лише лікар може оцінити ці значення з огляду на ваше здоров'я."
    ),
)

LANGUAGES: dict[str, Language] = {
    lang.code: lang for lang in (GERMAN, ENGLISH, TURKISH, ARABIC, UKRAINIAN)
}
