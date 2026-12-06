# Motion: timing and easing for video graphics

> Read before designing any animation (an ASS title, a HyperFrames slot, a Lottie asset).
> Principles adapted from the LottieFiles motion-design skill (MIT), rescaled from UI to video,
> plus timing rules from shipped edits.

## Before the first keyframe

1. What should the viewer feel? (urgency, calm, joy, authority)
2. One personality for the whole video, applied everywhere:

| Personality | Entrance | Easing | Overshoot |
|---|---|---|---|
| playful | 0.25-0.4 s | back-out | 10-20 % |
| premium | 0.45-0.7 s | cubic-bezier(0.4, 0, 0.2, 1) | none |
| corporate | 0.3-0.5 s | cubic-bezier(0.2, 0, 0, 1) | 0-3 % |
| energetic | 0.15-0.3 s | expo-out | 15-30 % |

   (UI tables are shorter; video is watched, not operated, so entrances run about 1.5x longer.)
3. The hero element: what the eye must land on first.

## Rules

- Never linear for movement: entrances decelerate (ease-out), exits accelerate (ease-in),
  things moving on screen ease both ends. Exits are 30-50 % shorter than entrances.
- One new thing at a time: the eye cannot follow two independent reveals. Stagger letters or
  items 20-40 ms (a cascade) or 50-100 ms (cards); keep the whole stagger under 0.5 s.
- Land on the word: the animation's landing frame meets the spoken payoff word. Start it
  `entrance duration` before the word (`lead` in the slot, or `at` in an ASS spec).
- Readable at 1x: a card that explains needs about 3 s minimum, 5-7 s typical; a beat accent in a
  fast montage can be 0.5-2 s because it only has to be recognised.
- Hold the final frame at least 1 s before a cut away; over a voice-over the graphic lasts at
  least as long as the narration it illustrates plus 1 s.
- A once-per-video trick (a flash, an inverted frame, a speed ramp) is a signature used once and a
  gimmick used twice.
- Distance scales time: a move across a third of the frame needs an intermediate key or more time.
- Typing text is centred on the full string's width, not the growing partial string, or it slides.

## Easing values

| Use | cubic-bezier |
|---|---|
| default on-screen | (0.2, 0, 0, 1) |
| emphasised entrance | (0.05, 0.7, 0.1, 1) |
| exit | (0.3, 0, 1, 1) |
| gentle / ambient | (0.4, 0, 0.2, 1) |
| overshoot settle | (0.175, 0.885, 0.32, 1.275) |

In ASS there is only the `\t` accel exponent (< 1 decelerates); in GSAP use `power3.out`,
`back.out(1.6)`, `power2.in`; in Lottie put the bezier in each keyframe's `o` and `i`.
