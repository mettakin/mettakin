# Spec: a thank you for a first story

Status: built.

## Why

"I wrote something personal and pressed the button. Did it work? Can I still change it?" Nobody answers that today. People also join without an email, so a forgotten password means a lost account, and nothing tells them.

## Done when

After their first story, a writer gets the [quiet dot](reports.md#the-writer-finds-out-on-their-own-page), and their page thanks them and tells them what they need to know, once.

## The shape

### The message has to be worth a dot

It says thank you, links to changing the story and who can read it, says where answers show up, and asks them to keep their password safe. It never asks them for anything else, like writing more.

### Shown once

Opening their page shows the message and clears the dot. The next time it's gone: a thank you that stays becomes furniture.

### Only for a story that's up

If the first story is hidden before they look, they read why it was hidden, not a thank you. The thank you waits for a story people can read.

### The password line is also on the join page

That's where people choose the password, and many will never write a story.

### One yes or no per member

`thanked` on the member. People who already had a story when this went live count as thanked.

## Privacy and security

No untrusted input. The message is on the writer's own page, and links only to their own story. The dot never says what it's about. Worst realistic outcome: someone misses the message, and everything in it can still be found on the site.

## Not now

- **A dot for "me too" and answers.** It needs its own thought about how often we want to call people back.
- **Getting back in without a password.** It needs an email or a recovery code.

## Tests

- A first story gives its writer a dot until they open their page, and nobody else one. A second story gives none.
- A hidden first story brings no thank you.
- The join page says we can't send a new password.
- By hand: join, write, follow the dot, on a phone and wide. The migration, on members with and without a story.

## Result

2026-12-21, on a local copy, in a real browser, on a phone (dark) and wide (light): a new member joined, agreed to the consent, wrote a story and got the dot on the next page. Their page thanked them, the link opened that story for changing, and the dot was gone. On the next visit the message was gone too, and a second story brought no dot. A draft started signed out, and an answer as the first story, brought the dot too. When the steward hid that answer first, its writer read why and got no thank you until they wrote a story that stayed up.

The migration, on three made-up members: the two with a story counted as thanked, also the one whose story was hidden. The one without a story didn't.

With the clearing taken out, the dot taken out, or hidden stories thanked for, the tests went red for each. Not tried: a real screen reader, and high contrast mode.
