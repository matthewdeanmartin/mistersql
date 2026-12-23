# Themes

Readers pick one of six in the page header and their browser remembers it. A
first visit gets Night if the device asks for dark, otherwise the default.

**To change the default**, set `default_theme` in `hugo.toml` to one of:

| id | Modelled on |
| --- | --- |
| `plain` | A public-service page: large, dark, unsurprising |
| `book` | A paperback page: serif, more space between lines |
| `timeline` | A 2012 social feed: compact, boxed |
| `manual` | A printed reference manual: dense, wide, ruled |
| `night` | An e-reader in the dark: grey on grey |
| `large` | The large-print shelf |

Themes live in `assets/css/themes.css` and set only colour, type and line width.
`assets/css/social.css` does the layout and names no colour or font. To add one,
write a block in `themes.css`, list it under `params.themes` in `hugo.toml`, and
add its id to `tests/test_site.py`, which checks contrast and the house rules.
