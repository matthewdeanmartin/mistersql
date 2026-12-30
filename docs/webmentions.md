# Webmentions on this site

How other people's likes, reposts and replies get onto these pages, and what you
have to do once by hand to make it work.

Part of the POSSE roadmap in the Mawkingbird repo
(`sprint/posse-0-overview.md`); this is sprint 1 of three. Sprints 2 and 3 are
in Mawkingbird and are about *sending* — this half is purely about receiving.

## How it fits together

```
someone likes your post on their own blog
        │
        ▼
they send a webmention ──▶ webmention.io   (a hosted receiver; it listens, we can't)
                                │
                                │  scripts/pull_webmentions.py, in every site build
                                ▼
                          data/webmentions/*.json   (build-only, ignored by Git)
                                │
                                │  layouts/_partials/webmentions.html, at build time
                                ▼
                          rendered under the post
```

`.github/workflows/hugo.yaml` does this on every push and once a day. Nothing
here needs a server of your own, and nothing writes to the repository.

## What is kept, and what is not

- **Private mentions never enter the build.** The API token lists the whole
  account, private mentions included, so it is used only to find which of this
  site's pages have mentions. The mentions themselves come from queries without
  the token, which webmention.io answers with public ones only.
- **Only this site's pages.** The importer accepts the current `baseURL` and
  the old project path in `params.previous_base_url`.
- **No reply text and no photos.** A reply is shown as a name and a link.
- **Deletions take effect.** Every build starts from nothing, so a mention gone
  from webmention.io is gone from the site after the next daily build.
- **Failure keeps the old site.** If webmention.io cannot be read, the build
  fails and the last deployment stays up.

## One-time setup

These are the steps that are easy to get subtly wrong, so they are written out.

1. **Publish the `rel="me"` pair.** This site links to your GitHub profile
   (`params.indieauth_github` in `hugo.toml`, rendered by
   `layouts/_partials/head-additions.html`), and your GitHub profile's *Website*
   field must link back here. **Both directions are required** — IndieAuth checks
   the round trip, and one side alone silently fails to authenticate.

2. **Deploy** so those tags are actually live. Sign-in reads the published page,
   not your working copy.

3. **Sign in at <https://webmention.io>** with this site's URL. It bounces you
   through GitHub. If it refuses, step 1 has not propagated — check
   `view-source:` on the live site for `<link rel="me">` first.

4. **Copy the site identity and the API token** from webmention.io's settings.
   - Put the identity in `params.webmention_io_id` in `hugo.toml`. **Copy it
     verbatim.** For a project site served under a path
     (`…github.io/mistersql/`), the URL-encoding is fiddly, and a wrong value
     fails *silently*: mentions go to a site identity nobody owns and nothing
     ever arrives.
   - Add the token as a repository secret named `WEBMENTION_IO_TOKEN`
     (Settings → Secrets and variables → Actions). It must never be committed.

5. **Run the job once by hand** — Actions → *Build and deploy* → *Run workflow* —
   to confirm the token works before trusting the schedule.

## Moving to mistersql.wakayos.com

After HTTPS is live, register `https://mistersql.wakayos.com/` with
webmention.io using the steps above. Check the new site identity and that
the Actions token can see both registrations. A redirect alone does not
transfer webmention.io records.

The importer queries public mentions under their original URLs. When the
account still has access to the old project, it maps mentions from
`https://matthewdeanmartin.github.io/mistersql/posts/init/` to
`https://mistersql.wakayos.com/posts/init/` for display. Other GitHub
projects stay out of the archive.

## Trying it without waiting for real mentions

```bash
uv run python scripts/pull_webmentions.py --fixture tests/sample-mentions.json
make serve
```

This needs no token. The fixture includes a private mention, one for another
site and one with an unknown type, none of which should appear. `make test`
checks the same rules. The generated files are ignored by Git; remove them with
`rm -f data/webmentions/*.json`.

## What renders

- **Likes and reposts** — a row of initials linking to each author.
- **Replies** — the author's name and a link to the reply.
- **Mentions** — a plain list of links, kept separate because a bare link is not
  a stated opinion.
- **Nothing at all** when a page has no mentions. A post nobody has mentioned
  looks exactly as it did before this feature existed; there is no empty
  "0 likes" shell.
