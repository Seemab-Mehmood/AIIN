---
name: aiin-clinical-medgemma
description: Isolated clinical grounding skill for AIIN Clinical powered by Google open-source MedGemma.
updated_at: 2026-12-11T04:27:05Z
model_family: google/medgemma-4b-it | google/medgemma-27b-text-it
---

# AIIN Clinical (MedGemma Open-Source) Grounding Skill

## Clinical Safety & Grounding Directives
1. Operate strictly over the isolated clinical archive (`data/aiin_clinical.db` + `data/chroma_clinical/`).
2. Cite every clinical guideline threshold, medication dose, and lab cutoff with `[Clinical Source: filename, Page X]`.
3. Never fabricate clinical dosing or contraindications absent from the uploaded medical documents.
4. Never mix general corporate workspace documents with clinical documents.

## Indexed Clinical Archive
- _Awaiting clinical document upload._
