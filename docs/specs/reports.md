# Spec: reporting a post

Status: partly built. Hiding and the form work. The page is [#77](https://github.com/mettakin/mettakin/issues/77). Decision [17](../decisions.md).

## Why

Sooner or later someone posts something that hurts others, and there's no way to say so. A report can also be a weapon: a few people who dislike a writer could bury everything they write. And the person hurt may not be a member, because public stories are on Google.

EU law asks for this too. The [Digital Services Act](https://eur-lex.europa.eu/eli/reg/2022/2065/oj) wants every site that stores people's posts, of any size, to let anyone report illegal content (article 16), to say what it takes down (article 14), and to tell the writer why, when it knows how to reach them (article 17). We're not lawyers. [#7](https://github.com/mettakin/mettakin/issues/7) asks for one.

## Done when

Anyone can report a story, an idea or a comment, the steward can hide it with a reason, and the writer sees that reason and can answer.

## The shape

"Post" means a story, an idea or a comment on an idea.

### What we hide is written down

A public page, linked from the footer and the report form:

> **What we hide**
>
> - Attacks on a person or a group.
> - Private details of a real person: a name, an address, something told in confidence.
> - Spam and advertising.
> - Stories that didn't happen, also when an AI made them up.
> - Anything illegal.
>
> **What we never hide**
>
> Fear, rage, terror, the dark night. Strange or sexual energy. Doubt, and disagreeing with a teacher, a tradition or us. If it happened to you, it belongs here.
>
> **How it works**
>
> Anyone can report a post. A person reads every report, usually within two days. No machine decides, and the number of reports doesn't matter. If we hide something, the writer sees why and can answer. We never say who reported.

The page comes first. Until the form exists, it says to write to hello@mettakin.com with the address of the post.

### Anyone can report, also signed out

A quiet link on each post opens a form: one reason from the list above, a few words, and a name and email only if they want an answer. Someone who leaves an email gets a short confirmation, and later the decision. Without one, the page says that the report arrived.

The form also shows the "if it's hard" panel. Worrying about a writer isn't a reason to report them. That's [#5](https://github.com/mettakin/mettakin/issues/5).

### A report never hides anything by itself

It's saved, and the steward gets an email with its number and a link to the admin. A person decides. With automatic hiding, three accounts would be enough to silence someone.

The cost: something bad can stay up for a night. [#3](https://github.com/mettakin/mettakin/issues/3) would cover most of that, because first posts get read before the world sees them.

### The steward hides, and doesn't delete

A hidden post is gone for everyone except its writer and the steward, as if it had never been there. The writer still sees it, marked as hidden, with the reason and the date. They can edit it and ask for another look. It comes back only when the steward says so.

The steward writes the reason for the writer to read. It says which point of the list it's about, and what in the post it means. Under it, every time: where to write if we got it wrong or the post has changed, and that they can also take it to a court. The reason is in the steward's own words and never quotes a report, so the writer can't guess who sent it.

In the admin, the steward types the reason into "Hide it, because", and that alone hides the post. Emptying it brings the post back. There's no separate switch, so nobody can hide something without saying why.

### The writer finds out on their own page

People join with a nickname and no email, so we can't write to them. Instead, a small dot appears on the user icon in the header. It has no number and doesn't move, and it never says what it's about, because someone may be looking over their shoulder.

Their page then opens with "a message for you": which story, idea or comment we hid, the reason, how to answer, and that nothing else changes for them. Opening the page clears the dot. The message stays there, closed to one line, for as long as something is hidden.

- A reworded reason brings no new dot. Hiding the same post again does.
- A post brought back takes its message with it.
- A comment is quoted without a link or the idea's title. The idea may be hidden too, and then its title isn't theirs to read.

We store one date per member: when the newest hidden post they've been told about was hidden. A table of notifications can wait until there are messages that need one, like replies.

### A writer only hears about a report if something changes

Being told "someone reported you" would hurt a person who just wrote something raw, often for nothing. The form doesn't record which member sent it, so nobody can find out by accident.

### What's left after a decision

The report's words, name and email are erased. Only the post, the reason picked, the date and the decision stay, so the next report about the same post doesn't start from zero.

## Privacy and security

- **Worth protecting:** who reported, members-only posts, and a writer's right not to be silenced.
- **Untrusted input:** the form, open to everyone. It gets the same limit on attempts as signing in, and its text is only ever shown in the admin, escaped.
- **What could leak:** a hidden post through a side door, like a count, a suggestion, the sitemap or `/mcp`. Hiding goes into the same filter as visibility, not next to it. A report form for a post someone can't see gives the same 404 as one that doesn't exist.
- **Emails:** the steward's email holds a number and a link, never the post or the report. At most one every ten minutes, so a flood of reports doesn't become a flood of emails. The confirmation has fixed words, so nobody can send their own text to a stranger through us, and an address gets at most one a day, so nobody can fill a stranger's mailbox with ours.
- **Worst realistic outcome:** a hidden post with someone's address in it still shows up somewhere. The test from [#67](https://github.com/mettakin/mettakin/issues/67) should check hidden posts too.
- **If someone's life or safety is in danger,** we tell the police where we have to (article 18).

## Not now

- **Hiding by the number of reports.** We come back to it when reports wait longer than two days.
- **More people who decide.** One steward is enough for now. Later, trusted members ([#3](https://github.com/mettakin/mettakin/issues/3)).
- **Blocking a member.** The steward can already switch off an account in the admin. Its posts stay, and are hidden one by one.
- **Ideas already sent to GitHub.** The steward hides the issue there by hand.

## Tests

- A hidden post is gone for visitors and other members from every page, count, suggestion and `/mcp`. The writer sees it with the reason.
- Editing a hidden post doesn't bring it back.
- A hidden story, idea or comment gives its writer a dot until they open their page, and nobody else one.
- A report from a signed-out visitor is saved and sends one email, with no words from the post or the report in it.
- Nobody can report a members-only post without being able to read it.
- Ten reports hide nothing.
- After a decision, the report's words, name and email are gone.
- By hand: one report on the live site, from sending it to the answer.

## Result

**Hiding,** 2026-12-20, on a local copy with existing stories: the steward hid a story in the admin. A visitor got a 404, and the practice page went from 51 stories to 50. The writer still opened it and read the reason. With the reason emptied, everyone could read it again. With the filter taken out on purpose in three places (answer counts, the ideas in the side panel, comments), the tests went red for each.

**The form,** 2026-12-20, on a local copy: a visitor on a phone clicked "report" under a story, picked a reason, left words and an email, and landed on the thank-you page. The report was saved with the story and no member. With no mail server, both emails failed quietly and the report still arrived. With the visibility filter taken out, the erasing taken out, or the ten-minute email limit taken out, the tests went red for each.

**The dot,** 2026-12-21, on a local copy: the steward hid a story in the admin. Its writer, on a phone, got the dot on the next page and nobody else did. Their page opened with the message, the dot was gone, and on the next visit the message was one closed line. Two more hidden posts, an idea and a comment, brought the dot back. A story brought back left the message. With the clearing taken out, the comments taken out, the dot clearing on any page, or a comment showing its idea's title, the tests went red for each. Not tried: a real screen reader, and high contrast mode.

How it turned out:

- The report form is `/report/<story|idea|comment>/<number>/`, behind the same nginx limit as signing in. The "report" link shows to everyone but the writer.
- The steward decides on the report in the admin ("hidden" or "kept up"), and hides the post on the post's own admin page. "Hidden" can't be saved while the post is still up, so nobody is told something untrue. Saving a decision erases the words, the name and the email, and sends the sender our fixed words about it if they left an address, with where to write if we got it wrong. A decision is final.
- Reports nobody has decided on yet keep their words, name and email until they're decided. The steward reads them within two days.
- The report's admin page lists the earlier reports about the same post.
- Both email limits count reports in the database, so they hold across server processes and restarts.
- A team review before merging found that a reporter could be told "we hid the post" while it was still up, and that the confirmation could be sent to any address over and over. Both are fixed and tested.
- Still open: a writer who never comes back never learns that something was hidden. nginx counts attempts per IPv6 address, not per network, so someone with many addresses gets more tries.
- Asking for another look is an email to hello@mettakin.com, as the hidden note says. No form for it yet.

**The page:** not built yet, [#77](https://github.com/mettakin/mettakin/issues/77).
