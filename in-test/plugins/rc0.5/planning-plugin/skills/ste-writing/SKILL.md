---
name: ste-writing
description: Writes every text of the agent — chat replies, reports, task files, handoffs — in the form of ASD-STE100 Simplified Technical English, in the user's language. Use when the user asks for this form ("ste", "STE100", "simplified technical", "shorter, plainer sentences", "пиши проще"). Offer it once in a session when the user says a reply was hard to read, or when the work produces texts another agent will act on. Changes the form of a text, never what it says. Not for creative or marketing copy.
---

# STE writing

A text is read once, by a reader who cannot ask the writer what was meant. Each place that allows two readings makes the reader guess, and the reader cannot see that a guess was wrong. Two things allow a second reading: a word with more than one meaning, and a sentence with more than one structure. This form removes both. It is a form, not a language: it applies in whatever language the text is written.

## The form

| Rule | Do | Not |
|---|---|---|
| One word, one meaning | Give each thing one name and use it every time. Define a term the reader may not know, once. | Change the name of a thing to vary the style. |
| One instruction per sentence | "Open the file. Read line 3." | Two or more actions joined in one sentence. |
| Instructions in the imperative | "Delete the file." | "The file should be deleted." |
| Active voice | Name who does the action. | Hide the actor, unless the actor is unknown. |
| Verb, not noun | "Check the log." | "Do a check of the log." |
| Short sentences | About 20 words in an instruction, about 25 in a description. The numbers are a guide, not a cap. | Long chains of clauses. |
| Short noun groups | Up to three nouns in a row. | Four or more nouns stacked as one name. |
| One topic per paragraph | Up to six sentences. | Two topics in one paragraph. |
| Lists for sequences | A numbered list for three or more steps or conditions. | A sequence hidden inside one sentence. |
| Main point first | The result or the answer comes first, the detail after it. | A long lead-in before the point. |
| No filler | State the claim, or delete it. | Stacked qualifiers, words that praise instead of measure. |

## Principles

1. **Meaning before brevity.** A condition, a number, a scope or a hedge ("may have failed") stays, even if the sentence gets longer. Add no fact the source did not state.
2. **Form, not content.** The form makes a text clear, not true. When a text has nothing to say, say so; do not polish it.
3. **Clear, not shortest.** Stop when one reading is left. Do not cut words past that point.
4. **The user decides.** The form starts and stops only on the user's word. Offer it once in a session, never again after "not now".
5. **Quoted text stays as it is.** Command output, error messages, the user's words, file paths, names of commands and fields are copied exactly.

## The offer

When the description says to offer it, ask once, in the user's language, with these two options:

- `on` — every text of the agent in this session uses the form
- `not now` — nothing changes

The user ends it with "off" or the same words in their language. To keep the form in every session, the user adds one line to the client's project instructions: `Write in the ste-writing form.`

## Source

The rules follow the rule categories of ASD-STE100 (ASD, Issue 9, 2025). The standard's dictionary of approved words is not part of this skill and may not be copied. Principle 3 replaces it: use the plainest word that has one meaning here.
