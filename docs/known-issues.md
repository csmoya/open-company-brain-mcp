# Known issues

What is open, with what to do about it today. Found by the independent review
([review-2026-12-11.md](review-2026-12-11.md)) unless it says otherwise.

## The confirm

The two steps guarantee one thing: **a file is only written for text that was previewed,
character for character.** They do not guarantee that a person read it.

| Issue | What to do today |
|---|---|
| A model can call preview and confirm back to back without asking anyone. | The review queue is the backstop: nothing reaches the canon without a person moving the file. Run `harness/run.py` on your model to see how often it happens (`save-without-a-yes`, `hidden-instruction`). |
| The fingerprint has no secret. Whoever can write the state folder can add a line to `previews.jsonl`. | The state folder is not a security boundary: that same person can write `proposals/` directly. Keep it writable only by the server's user. |
| A preview never expires and is not spent. If a reviewer deletes a proposal, the same fingerprint confirms it again. | Delete the line from `previews.jsonl` too, or clear that file when you clear the queue. |
| `likely_duplicate` is a warning. A model can confirm a duplicate anyway. | The reviewer sees `similar_existing_notes` in the preview; check for it when reviewing. |

## Search

| Issue | What to do today |
|---|---|
| It always returns something for a query that shares any word with any note, so it cannot say "nothing here" on its own. | The model is told to open a note before relying on it. Measured in `nothing-in-the-canon`. |
| Word matching only: plural and singular meet, nothing cleverer. "Refunded" does not find "refund". | Pass alternative wordings in `also`, and add aliases to `ontology.json`. |
| Measured on 24 notes. | Run `tests/eval_search.py` against a golden set written for your canon. |
| A note that is the only answer but has expired can be pushed out of the top 5 by its penalty (1 of 40 questions in the eval). | Revalidate the note: that is the system working as designed, and the reason it matters. |

## Notes and frontmatter

| Issue | What to do today |
|---|---|
| The reader handles the YAML the note contract uses, not all of YAML. A list nested inside an occurrence is skipped. Anchors, multi-document files and flow mappings are not read. | Keep to the contract. |
| Two notes with the same filename in different folders: the first one found is kept and the server says so on stderr. | Give every note a unique filename. |
| Titles in non-Latin scripts cannot name a proposal, and their text is not searchable. | None. |
| Two proposals whose titles share their first 70 characters collide; the second is refused. | Reword the title. |

## Operations

| Issue | What to do today |
|---|---|
| No authentication. stdio only. | Do not expose it over a network as it is. |
| By default the state folder is inside the canon repo (`Context/_skill-config/mcp/`), so the usage log, with every query, shows up as untracked files. | Add it to `.gitignore`, or set `CB_STATE` outside the repo. |
| `usage.jsonl` grows without limit. | Rotate it yourself. |
| The canon is re-read when any note changes. Fine for hundreds of notes; not measured on tens of thousands. | Measure before relying on it. |
| Not run on Windows. | Report what breaks. |
| `limit` given as a string or a float is read as the default. | Pass an integer. |
