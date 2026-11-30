# Interview rounds

How questions go to the user.

Ask in rounds. A round holds every question whose prerequisites are settled; a question that
depends on an open one waits for the next round. Facts come from tools, never from questions.

**Q1 — <what is being decided>**
<one line on why it is open>

- A <option> — <consequence>
- B ★ <option> — <consequence>
- C <option> — <consequence>

Reply `1A`, `1B` or `1C`, or describe your own.

`proceed` takes every ★; a skipped question takes its own. Recompute the round after each answer.
The interview ends when nothing is left open, for a small request after one round.
