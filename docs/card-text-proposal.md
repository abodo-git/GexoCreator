# Card text: what is wrong and how it gets fixed

## What is wrong today

Cards are built ad hoc, so nothing owns the text inside them.

| Where | Container | Problem |
| --- | --- | --- |
| `app.py:681` platform card | `padding=12` | title has no `max_lines`, no `overflow` |
| `app.py:860`, `:868` info cards | `padding=12` | same, and the poster image has no fixed width, so the text column can be squeezed |
| `app.py:1390` scene card | `padding=10` | same, and a different padding from the others |
| `app.py:527` project row | bare `ListTile`, no `content_padding` | padding comes from the framework's default, not from the card |

Two consequences, and they are the two defects the user sees:

1. **Geometry.** A title with no `max_lines` and no `overflow` grows wider or taller than the box that
   holds it. Where the text is in a `Row` with the poster, the text column has no reserved width, so a
   long title pushes against, and then past, the card's border.
2. **Spacing.** The gap between a title and its description is the `ListTile` default on one screen, `6`
   on the next and `2` on a third. That is why some cards read as a hole and others as cramped.

## The fix

One shared card shell, used by all four sites:

- a single `Container` with `padding=14` and one border radius, so every card has the same inner box;
- the content is a `Column` that owns the full inner width, with the poster given an explicit width so
  the text column can never be squeezed to nothing;
- every title and description gets `max_lines` and `TextOverflow.ELLIPSIS`, so text cannot be wider or
  taller than the box that holds it;
- **one** constant for the title-to-description gap (`CARD_TITLE_GAP = 4`) and one for the gap between
  sections (`12`), applied in the shell rather than at each call site.

`14` and `4` are starting values taken from what the code has today, not measurements. If the pixel test
says otherwise, they move and the report says why. What matters is that there is exactly one number and
the test holds it.

## How it is proven, not asserted

A browser test that, for every card on the projects screen and the scene screen:

- reads the card's border box and the ink box of every text inside it, and fails if any text box crosses
  the border or comes within 2 px of it;
- reads the rendered gap between a title's last line and its description's first line and fails unless it
  **equals** `CARD_TITLE_GAP` within one pixel for line-height rounding. Not a band: a band fitted around
  the number it measures will pass a wrong number that happens to sit inside it.

It runs in **Arabic RTL first**, because this app is Arabic-first: the poster side, the text column and the
ellipsis all sit differently there, so a card that passes in English and clips in Arabic is the likely
failure rather than the unlikely one. English runs second.

The test must be shown red on the current build before it counts, and the frames at 9x16 and 1x1 go in the
report, measured on ink rather than on boxes.
