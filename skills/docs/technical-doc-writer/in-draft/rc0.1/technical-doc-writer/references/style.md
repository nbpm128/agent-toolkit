# Style: one reading, no empty words

> Read before writing the first section of a document in a session, and give it to anyone who
> rewrites a section. The form applies in every language: rules name patterns, not words of one
> language.

The reader reads once and cannot ask the writer. Two things give a second reading: a word with
more than one meaning, and a sentence with more than one structure. The form below removes both.
The bans after it remove words that carry no claim: they make the reader search for a fact that
is not there.

## The form

The rules follow the rule categories of ASD-STE100 Simplified Technical English. The standard's
dictionary of approved words is not used; instead, use the plainest word that has one meaning
here.

| Rule | Do | Not |
|---|---|---|
| One word, one meaning | Give each thing one name and use it every time, in every document of the set: the name in `work/terms.md`. Define a term the reader may not know, once. | Change the name of a thing to vary the style. |
| One instruction per sentence | "Open the file. Select the row." | Two or more actions joined in one sentence. |
| Instructions in the imperative | "Delete the file." | "The file should be deleted." |
| Active voice | Name who does the action: the reader, the system, the administrator. | Hide the actor, unless the actor is unknown. |
| Verb, not noun | "Check the log." | "Perform a check of the log." |
| Short sentences | About 20 words in an instruction, about 25 in a description. A guide, not a cap. | Long chains of clauses. |
| Short noun groups | Up to three nouns in a row. | Four or more nouns stacked as one name. |
| One topic per paragraph | Up to six sentences. | Two topics in one paragraph. |
| Lists for sequences | A numbered list for three or more steps or conditions. | A sequence hidden inside one sentence. |
| Main point first | The result or the answer first, the detail after it. | A long lead-in before the point. |
| Conditions before actions | "If the import fails, open the log." | "Open the log if the import fails." in a step. |

Meaning beats brevity: a condition, a number, a scope or a hedge that a source states stays, even
if the sentence gets longer. Stop shortening when one reading is left.

## Bans

Each ban is a pattern that adds words and no claim. Fix it with the replacement, never by
deleting a fact.

| Pattern | Looks like | Replace with |
|---|---|---|
| Inflated importance | "plays a pivotal role", "is a cornerstone of", "represents a shift" | What the thing does. |
| Praise instead of measure | "seamless", "robust", "powerful", "cutting-edge", "easy" | The measure or the fact: "imports 10,000 rows in under a minute", or nothing. |
| Fashionable filler verbs and connectors | "leverage", "utilize", "delve", "furthermore", "it is worth noting" | The plain verb; no connector. |
| Copula avoidance | "serves as", "acts as", "boasts", "features" where "is" or "has" works | "is", "has". |
| Synonym cycling | the same thing called "report", "export", "file" in one section | One name, every time (form rule 1). |
| Vague authority | "experts recommend", "it is widely known", "best practice says" | The fact a source proves, or delete the claim. |
| Source as authority | "the user decided", "as the customer said", "according to the requirements author", "as stated on <site>" | The fact alone: "The service accepts up to 100 requests per minute." The source stays in sources/sources.md. |
| Outside reference without a link | "see the vendor's guide", "as described in the X documentation" | A link from `work/trusted-sources.md`, or the fact itself with no reference. |
| Hedge stacks and leftover hedges | "may potentially", "to some extent" beside a sure claim | The one real condition, or no hedge. |
| Agentless passive | "the data is processed", "it is recommended to" | The actor and an active verb (form rule 4). |
| False agency | "the system decides", "the data tells us" for a human choice | Who decides, or the rule the system applies. |
| Overview openings and recap closings | "This guide covers…", "In this section we will…", "In summary…" | Start with the first fact; end on the last step or fact. |
| Heading echo | a heading followed by one line that repeats it | A fact, or nothing. |
| Question headings | "How does export work?" | A statement: "Export". |
| Hedged-enumeration opener | "There are several ways to…" | The ways, as a list. |
| Change history in a description | "now uses", "was added", "previously" | The current state. History belongs in release notes. |
| Chat residue | "Sure!", "I hope this helps", "Let me explain", "Step 1: let's think" | Delete. |
| Rhetorical devices | "not just X but Y", forced triads, aphorisms, "The catch?" | The plain claim. |
| Decoration | bold on random phrases, emoji, bold-label bullets for prose | Bold only for UI labels the reader must find. |
| Unfilled template text | `{{…}}`, "[insert]", "XX-XX" | The fact, or a gap marker the register allows. |

## Not adopted

Advice to vary sentence rhythm, to pick a less predictable word or to add a personal voice is not
used. It adds readings, and in documentation the reader's predictability is the goal.

## Self-check before a section is done

1. Every term has one name, the one in `work/terms.md`, and every new term is defined once. A
   new name the reader will meet gets a row there.
2. Every step is one action in the imperative, numbered when there are three or more.
3. No line in the bans table matches the section.
4. Every claim about the system is in sources/sources.md; every unknown is in work/gaps.md.
5. Every example — a command, a request, a response, a code fragment — is a claim too: it comes
   from a source (a test, an API description, a document, the user's answer) and is not
   invented or run to produce it.
6. No fact names who gave it. A statement from the user's chat is written as a fact.
7. Nothing names a code line, a source path, a working file or an id the reader cannot open. An
   outside link is one from `work/trusted-sources.md`.
