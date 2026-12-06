# Genre: talking head with image overlays

> Read when the brief's genre is talking-head-overlays: one continuous take that is never cut, with
> pace carried by graphics that hard-cut in on the nouns ("images pop up while she talks").

## Four acts

| Act | Share of runtime | Overlay | Face covered? |
|---|---|---|---|
| title plate | first ~3 % | a short serif title and a small pill | no |
| found footage | next ~20 % | clips, memes, stills parked above the eyeline | no |
| designed cards | the body, ~65 % | opaque full-frame cards (skeleton UI, prompt text on black) | yes, completely |
| CTA | last ~8 % | one banner, nothing else | no |

The serif face appears exactly twice: the opening plate and the closing banner. A persistent
banner across the body is the most common way to get this style wrong.

## Rules that carry the style

1. **Never cut the footage.** Keep the take whole; this genre keeps its pauses (about 15 % of the
   runtime). The EDL is one range.
2. **Containers hard-cut.** Cards and images appear at full opacity on one frame and leave the
   same way: no fades, slides or scale-ins at container level. Their insides may animate.
3. **Land on the noun.** A container cuts in within ±0.2 s of the onset of the word it depicts,
   never on a function word. Anchor each slot to that word (`anchor`, no `lead`).
4. **Empty skeletons.** Strings inside a card are grey bars: the card shows the shape of a system
   without asking anyone to read it.
5. **No audio assets.** No music, no effects.

## Two decisions to raise before building

- Which act boundaries (the exact words where act 2 and act 3 begin).
- Whether word-by-word captions run over the cards or stop during act 3.

## Engines

Cards and skeleton UI: hyperframes (layout, opaque full frame). Title plate and CTA banner: ass or
hyperframes. Found footage parked above the eyeline: a hyperframes slot that places the clip (a slot
file is composited full-frame at 0,0, so position and size live inside the slot).
