# Publishing a finished run

Posts the summary as one page in Confluence or Notion, through the PM's own connector, for the
people who approve or challenge the priority. It is optional, and it is the only step in which a
run writes anything outside its own folder.

Offer it once, after the run is `done`. Also follow this page when the PM asks to publish a run
they name. If they decline, the run ends as it always did.

Ask one question at a time, with your recommendation.

## 1. Check that it can be published

Before any question:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/render_page.py" <slug> --ready
```

If it exits 1, relay the reason and stop. `PUBLISH_BLOCKED` names another run that is still
collecting evidence: the write guard would deny the post until that run moves on. Never change
another run's phase to get past it, unless the PM says that run is abandoned.

## 2. Ask where

1. **Which destination.** Offer only Confluence and Notion, and only the ones with a tool in this
   session that can create a page. With neither, do step 3, then say `page.md` can be pasted by
   hand, and stop.
2. **Which place.** The Confluence space and parent page, or the Notion parent page. Look it up with
   the connector's read tools and confirm the one you found by its name.

Skip the second question when `state.json` already has that destination under `published`: you are
updating that page. Say so, with its link.

## 3. Preview

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/render_page.py" <slug>
```

It writes `$RUN/page.md` and prints the title. Show the PM the whole page, not a description of it,
and ask whether to post it. Say that the argument is posted as written, and that the source list
carries no quotes or customer names.

- **A different title:** run it again with `--title "<title>"`.
- **A change to the argument:** change it in `summary.md`, then run the script again. Never edit
  `page.md`: the next render would discard the change, and the summary and the page would disagree.

**Post nothing without a clear yes to this page.** A yes covers only the text the PM was shown: if
the page changes, show it and ask again.

## 4. Post

Set `phase: "publishing"` in `state.json` first. The guard then asks the PM before each connector
write, so a permission prompt is expected here.

- **Post it yourself, from this session, never from a subagent.**
- **Title and body.** The first line of `page.md`, without its `# `, is the page title. Everything
  after it is the body.
- **Send the body unchanged.** Read the create tool's own description for the format it takes. If it
  accepts Markdown, send the body as it is. If it does not, convert the same text to the format it
  names, and change no words.
- **Choose nothing for the PM about who can see the page.** If the tool makes you choose between a
  draft and a published page, or between private and shared, ask.

**Updating a page that is already there.** Read it first.

- If its version is not the `version` you recorded, or none was recorded, somebody may have edited
  it. Say so and ask: overwrite it, or create a new page.
- If it is gone, say so and offer a new page.
- Otherwise replace its title and body.

## 5. Check the page

Read the page back. Compare its section headings and the number of rows under Sources with
`page.md`, and tell the PM about any difference. A page that arrived cut short looks finished to
everyone who was not in this session.

## 6. Finish

- **Posted:** record it in `state.json`, one entry per destination, replacing the earlier one:

  ```json
  "published": [{"destination": "confluence", "page_id": "123", "url": "https://…",
                 "title": "Product discovery: …", "date": "2026-12-17", "version": "4"}]
  ```

  `version` is the version number or last-edited time the connector reports after the post, or
  `null` if it reports neither.
- **Cancelled or failed:** record nothing. Say what happened, and that `page.md` can be pasted by
  hand. Do not repeat a failed post on your own: first check whether the page was created anyway.

However it ended, posted, cancelled or failed, set `phase: "done"` and commit (`git -C`, see
[merge-and-check.md](merge-and-check.md)). While the phase is `publishing`, the guard asks before
every connector write in this folder, whatever it is for. Then give the PM the link.

## Resuming

A run found in `publishing` stopped partway through a post. The page may already exist, and posting
again would make a second one. Look for it by its title in the place the PM chose, or ask them,
before posting anything. If it is there, go on from step 5. If it is not, ask whether to post or to
stop, and finish as above either way.
