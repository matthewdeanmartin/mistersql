# Roadmap

What this site is for: keeping my posts up when the networks they were written
on fall over, close, or put up walls. It is built from export files. Everything
else is optional.

`sprints/roadmap.md` holds the original build plan and the privacy contract,
which still applies.

## Refreshing the archive (how it works today)

1. Mastodon: Settings, Import and export, request an archive. Save the zip
   outside this repository.
2. `make update-mastodon-corpus MASTODON_ARCHIVE=/path/to/new.zip PERSONA=mistersql OWNER_CONTROLLED=YES`
3. `./go.sh`

Twitter: same idea with `make promote-public-corpus`, see `docs/publication.md`.

Data currently ends 2026-11-10 (Mastodon) and 2026-07-22 (Twitter).

## Planned

### Archive plus recent, for Mastodon

The archive stays the permanent record. Each build also fetches public posts
newer than the archive, so the site is current between exports, and exports
become occasional.

- Fetch without a login. Mastodon does not return followers-only posts or
  direct messages to an anonymous request, so they cannot leak.
- Never commit what was fetched. A recent post I delete then disappears at the
  next build. A new archive makes the rest permanent.
- Start a few days before the archive ends, so a thread that spans the boundary
  is whole. Source IDs are the same in both, so URLs do not change.
- Reuse the sanitizer and thread rules in `scripts/social_archive/mastodon.py`.
- If Mastodon cannot be reached, publish the archive alone. The site must not
  depend on the network it exists to outlive.
- GitHub turns off scheduled workflows in a public repository after 60 days
  without activity. Unattended refreshes need an answer to that first.

### LinkedIn posts

From LinkedIn's data export, by hand, like Twitter. Needs a third adapter beside
`twitter.py` and `mastodon.py`, a `linkedin` source in the public corpus
allowlist, and a look at a real export to learn what it says about visibility.
If it does not mark who could see a post, the importer needs the same explicit
"these were public" confirmation Twitter has.

## Left alone

- **Webmentions.** Working, and not worth more effort.
- **Custom domain.** Costs money.
- **Twitter automation.** Too few new posts to matter.
- **Images.** Deferred; see the media section of `sprints/roadmap.md`.
