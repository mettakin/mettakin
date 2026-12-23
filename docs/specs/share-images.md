# Spec: a picture for every shared story

Status: built.

## Why

"I sent my story to a friend, and the link looked like an ad for the site." Every link we share shows the same general picture, so nobody can tell which story is behind it.

## Done when

A link to a public story, pasted into a chat or a social network, shows a picture with that story's title and its writer's name.

![A dark picture with a test story's title in large pixel letters and the writer's name under it](../images/share-image.png)

## The shape

### Only the title and the name

Both already travel with the link today, as text. The story itself stays on the site, where its writer can change it, hide it or delete it.

### Only what a signed-out visitor can see

The picture's address uses the same filter as the story's page, for a signed-out visitor, whoever asks. Members-only, hidden and withdrawn stories give the same 404 as one that doesn't exist.

### Drawn by us, without a new dependency

The usual way is an image library, and we keep [dependencies](../code.md#dependencies) near zero. [GNU Unifont](https://unifoundry.com/unifont/) is a pixel font that stores every letter as a few numbers in a text file, so about a hundred lines of Python can draw it. It covers nearly every language, fits our pixel icons, and may be shipped with our code (SIL Open Font License, next to the font). It adds 1.8 MB to the repository.

### Some languages get the general picture

Hebrew and Arabic run from right to left, and scripts like Devanagari join their letters. Drawn letter by letter, they'd come out wrong. A wrong title is worse than a general picture.

## Privacy and security

- **Untrusted input:** the title and the name. Titles have at most 120 characters and names 150, and the text only ever becomes pixels.
- **What could leak:** a members-only title through the picture's address. See the filter above.
- **What we can't take back:** a chat or a social network keeps its own copy of the picture, as it does with the title today. Ours is cached for an hour.
- **Load:** a picture takes under a tenth of a second to draw, and the last 256 stay in memory. There are only as many pictures as public stories, so asking for the same ones again costs almost nothing.

## Not now

- **A quote from the story.** It would need the writer to pick the words.
- **Pictures for practices and phenomena.**

## Tests

- A public story's page points to its own picture, and that address gives a PNG of the size we promise.
- Members-only, hidden and withdrawn stories give a 404, also to a member who can read them.
- Titles in Polish, Chinese and Cyrillic are drawn. Hebrew, Arabic and Hindi ones get the general picture.
- The longest title and the longest name stay inside the frame.

## Result

2026-12-21, on a local copy: a public test story's page pointed to its picture, a members-only one gave a 404 like a story that doesn't exist. Pictures of short, long, Polish, Cyrillic and Chinese titles and one with an emoji were looked at by eye. Each is 3 to 5 KB and took 60 to 80 ms to draw the first time.

With the filter taken out, the filter asking the signed-in member instead of a visitor, the shortening taken out, or right-to-left titles let through, the tests went red for each. Not tried: how each chat and social network shows it. That needs the picture to be live.
