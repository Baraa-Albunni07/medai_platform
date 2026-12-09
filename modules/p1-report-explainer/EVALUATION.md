# P1 Report explainer: evaluation

How well does MedGemma 4B, held in by the module's checks, explain synthetic
laboratory reports to patients? This report has two parts: automatic
measurements on 30 reports and 20 translations, and a manual review of a
sample.

> Synthetic data (Synthea) only. Reviewed by the developer, a student, **not
> by a clinician or a native speaker of every language**. A research
> prototype, not a medical device. The numbers describe this sample. They are
> no proof of safety.

## Setup

| | |
| - | - |
| Model | `medgemma:4b`, Ollama digest `9fe4e9a6c9bd`, temperature 0, seed 42 |
| Hardware | laptop RTX 5070 (8 GB), Docker Desktop on Windows |
| Date | 2026-12-09, run of 8 min 48 s |
| Sample | 10 basic metabolic panels, 8 blood counts, 8 lipid panels, 4 comprehensive metabolic panels: 30 reports, 264 values, 48 outside their range, 24 without a range in the table |
| Translations | the first 5 explanations into English, Turkish, Arabic and Ukrainian (20) |
| Selection | deterministic: per panel the newest report of the first patients by id |
| Code | the module as committed, same pipeline as the service (facts, model, checks, translation); nothing is written to FHIR |

Raw results, including every text: [eval/results/2026-12-09.json](eval/results/2026-12-09.json).
Scripts: [eval/run_eval.py](eval/run_eval.py) and [eval/summarize.py](eval/summarize.py).

```bash
docker compose cp modules/p1-report-explainer/eval p1-explainer:/app/
docker compose exec -w /app p1-explainer python -m eval.run_eval /tmp/p1-eval.json
docker compose cp p1-explainer:/tmp/p1-eval.json modules/p1-report-explainer/eval/results/
python -m eval.summarize eval/results/<date>.json
```

## Automatic measurements

"Accepted" means that the explanation passed the checks (after at most one
retry) and could be stored as a draft for a doctor. "Explained" means that
every value outside its range has a sentence that cites it with the right
direction. Flesch-Amstad is the German reading ease (higher is easier; 60-70
counts as plain language).

### German explanations

| Panel | Reports | accepted | values outside range | explained | sentences removed | sentences per report (median) | words per sentence (median) | Flesch-Amstad (median) | seconds (median) |
| ----- | ------: | -------: | -------------------: | --------: | ----------------: | ----------------------------: | --------------------------: | ---------------------: | ---------------: |
| Basic metabolic panel | 10 | 10/10 (100 %) | 16 | 16/16 (100 %) | 0 of 76 | 8.0 | 12.3 | 80.2 | 7.3 |
| Blood count | 8 | 8/8 (100 %) | 10 | 10/10 (100 %) | 3 of 79 | 9.5 | 11.0 | 71.2 | 11.8 |
| Lipid panel | 8 | 8/8 (100 %) | 6 | 6/6 (100 %) | 0 of 32 | 4.0 | 11.8 | 62.6 | 3.2 |
| Comprehensive metabolic panel | 4 | 4/4 (100 %) | 16 | 16/16 (100 %) | 0 of 60 | 15.0 | 12.4 | 76.7 | 9.9 |
| **All** | 30 | 30/30 (100 %) | 48 | 48/48 (100 %) | 3 of 247 | 8.0 | 12.1 | 72.6 | 7.9 |

4 of 30 explanations needed the retry. The 3 removed sentences all came from
blood counts, and all three called a value normal or low that the code had not
flagged that way. Two of them were about values that have no range in the
table (distribution width of red cells and of platelets).

### Translations

| Language | Translations | accepted | sentences kept | sentences removed | seconds (median) |
| -------- | -----------: | -------: | -------------: | ----------------: | ---------------: |
| English | 5 | 5/5 (100 %) | 30 | 10 | 8.9 |
| Turkish | 5 | 5/5 (100 %) | 40 | 0 | 6.0 |
| Arabic | 5 | 5/5 (100 %) | 40 | 0 | 6.7 |
| Ukrainian | 5 | 4/5 (80 %) | 32 | 0 | 5.9 |

| Reasons (translations) | Count |
| ---- | -----: |
| number wrong or new, or measured value missing | 10 |
| whole text rejected: value outside its range left unexplained | 1 |
| whole text rejected: within/above/below word does not match the computed flag | 1 |

- **English:** all 10 removed sentences are one pattern. For values in range,
  the model kept the range but dropped the patient's value ("Your sodium is
  within the reference range of 135 to 145 mmol/L."). The rule "the measured
  value must stay" removed them. A patient would see 5 or 6 of 8 values
  explained in English. The value table on the handout still lists all of
  them.
- **Ukrainian:** the rejected translation said that bicarbonate was "below
  the norm, 21.11 mmol/L, within 23 to 30 mmol/L". That contradicts itself, so
  the rejection is correct. The doctor sees the problems and can use the
  German text or try again.

## Manual review

Read by the developer: 4 German explanations (one per panel), one report in
all four languages, and every removed sentence and rejection.

**German: correct, but a list.** In the four explanations every value, range
and direction matched the report. There were no diagnoses, no advice and no
invented numbers. But the text is a list: "Ihr X liegt mit … im
Referenzbereich von … bis …", one sentence per value. It hardly says what a
value means. It does in the blood count ("Größe der roten Blutkörperchen")
only because that wording is already in the fact names written by the code.
Smaller flaws:

- awkward phrases for one-sided limits: "oberhalb des Referenzbereichs unter
  130 mg/dL";
- vague sentences such as "Ihre roten Blutkörperchen haben eine Größe, die im
  Referenzbereich liegt". These are true for MCV, which is cited, but they
  also stand in for the distribution width, which has no range;
- a grammar slip in development runs ("Ihr Rote Blutkörperchen").

**Translations: right numbers, sometimes the wrong word.** The checks hold for
numbers and directions in all accepted translations. They do not catch a
wrong word for the substance. Seen in this run (report `0d6a874a`):

| Language | Problem | Effect |
| -------- | ------- | ------ |
| Arabic | "اليوريا في البول" (urea *in urine*) for urea nitrogen in blood | wrong body fluid |
| Arabic | decimal point and comma mixed within one text, garbled unit "ملغ/دي سي" | confusing |
| Arabic | an added "يُرجى ملاحظة" ("please note") before the high creatinine | tone; it may alarm |
| Ukrainian | "сечовино-нітритний азот" (urea-*nitrite* nitrogen) | wrong substance |
| Ukrainian | "Ваша креатинін" (wrong gender), "хлорід" (misspelt) | grammar |
| Turkish | "Harnstoff-Stickstoff" left in German | not translated |
| Turkish | "referans aralığı 8,5 ile 10,2 mg/dL arasındadır" (states the range, not that the value lies in it) | less information |
| English | value dropped in sentences about values in range (removed by the checks, see above) | shorter text |

Seen in development runs with the same model: Arabic "creatine" for
creatinine, Arabic "cholesterol" for triglycerides, "ammonia nitrogen" for
urea nitrogen, and a Turkish sentence that added
"Blutfette gut" ("blood fats fine"), which is not in the original.

This is why the record shows every translated sentence with its checked German
original, and the handout states that it was written with AI. A translation
should only be given to a patient after someone who reads the language has
checked it.

## What the evaluation changed

- **Checker fixes from the data:** Ukrainian "при нормі 23-30" ("with a norm
  of 23-30") names the range. The checker read it as "normal" and rejected
  correct translations. A first run also used an image older than the
  committed checker. Both are fixed, with tests, and this run used the
  committed code: Ukrainian went from 2/5 to 4/5.
- **Conservative on purpose:** in an earlier run the German sentence "Weiße
  Blutkörperchen sind wichtig für den Kampf gegen Infektionen" was removed
  because "Infektion" is on the disease list. That is correct medical
  background, but the module removes such sentences rather than judging
  them, and accepts the loss.

## Limits of this evaluation

- **Small sample, one model:** 30 reports, 4 panel types. Synthetic values
  rarely lie far outside the range.
- **Not exactly reproducible:** temperature 0 and a fixed seed, yet two runs
  on the same day gave different blood count texts (101 vs. 79 sentences,
  4 vs. 3 removed). Ollama on a GPU is not bit-exact. The digest of the model
  build is stored with every draft.
- **No clinical or native-speaker review:** the manual review covers 4 German
  texts and one report per language, read by the developer. Medical quality
  and the wording in Turkish, Arabic and Ukrainian are not proven.
- **Reading ease is estimated:** Flesch-Amstad counts vowel groups as
  syllables. Very short, repetitive sentences score well even when they say
  little.

## Conclusion

Within its rules the module works on this sample. It accepted every German
explanation, explained every value outside its range in the right direction,
and invented no numbers, diagnoses or advice. "Facts from code, words from the
model" shows in what the checks removed: wrong directions, invented ranges,
dropped values. What the checks cannot see is the weak side of a 4B model:
monotonous lists instead of explanations in German, and wrong substance names
in translations. Next steps would be a larger model (or Claude for
translations, as the roadmap plans), a glossary of fixed translated test
names from code, and a review by clinicians and native speakers.
