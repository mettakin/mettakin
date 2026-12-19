# Spec: unfinished drafts

Status: built.

## Why

Anyone can write first and join after. Until then the draft waits in their browser's session, for up to two weeks. On a shared computer, the next person who opens the writing page reads it. And after joining, the writer sees the form again, with nothing saying that the story isn't shared yet.

## Done when

A signed-out draft is gone after an hour, anyone can clear it with one click, and the page says that the story isn't shared yet.

## The shape

### A signed-out session with a draft lasts an hour

Joining takes a few minutes. The whole session expires, not only the draft, so the browser forgets it too. Signing in brings back the normal length. From then on the draft belongs to that member's session, and signing out clears it.

### The page says so, and offers a way out

Next to the draft: the story isn't shared yet, and a "start over" button that clears it.

### Expired sessions are deleted every night

Django only ignores them, so the text would stay in the database. A timer runs `clearsessions` at 03:30 UTC, before the nightly reboot.

## Privacy and security

- **Worth protecting:** what someone wrote before they decided to share it, and before they gave consent.
- **Untrusted input:** none new. "Start over" only clears the session it's sent from.
- **What could leak:** within the hour, the next person in the same browser can still see the draft. The button is there for both of them.
- **Worst realistic outcome:** someone on a shared computer reads a private story. An hour instead of two weeks makes that far less likely.

## Not now

Saving drafts for signed-in members. Nobody has asked for it.

## Tests

- A signed-out draft's session ends after an hour, and signing in brings back the normal length.
- The draft page says it isn't shared yet. An empty form doesn't.
- "Start over" clears the draft, also when the fields are empty, and shares nothing.
- By hand: the timer runs on the server, and expired sessions are gone.

## Result

2026-12-19, in Chrome on a local copy: the browser keeps a signed-out draft for 60 minutes, and 14 days after joining. The note shows before and after joining, "start over" clears the draft, and sharing works as before. `clearsessions` deleted an expired session and kept a live one.

Live the same day: mettakin.com keeps a signed-out draft for 60 minutes. The cleanup job ran once by hand without errors and left no expired sessions, and the timer is set for 03:30 UTC.
