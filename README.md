Source code for Pranjal Naman's academic website. Design adapted from Jon Barron's personal website (https://jonbarron.info/, https://github.com/jonbarron/jonbarron.github.io), used with permission per its original README.

## Updating the site

Papers, news, citation counts and the lists at the bottom of the page live in plain text files:

| What                                                     | File                  |
|----------------------------------------------------------|-----------------------|
| Papers (Research section)                                | `content/papers.toml` |
| News                                                     | `content/news.toml`   |
| Education & Experience, Awards, Academic Service, Teaching | `content/cv.toml`   |
| Citations box (copy the numbers from Google Scholar)     | `content/citations.toml` |

Each file explains its fields at the top. To add something, copy an existing block, put it at the top of its list, and edit it. Paper numbers, column counts and shortened author names are worked out for you.

**On GitHub's website (or phone):** edit the file and commit. The "Build page from content files" workflow rebuilds `index.html` and the live site updates within a couple of minutes. If the file has a mistake, the workflow fails, GitHub emails you, and the run's log says what to fix.

**On your computer:**

```
python scripts/build.py          # rebuild index.html from content/
python -m http.server 8000       # preview at http://localhost:8000
```

Then commit and push both the content file and `index.html`. Run `git pull` first if you have edited on GitHub since.

Everything else in `index.html` (intro, links, photo, footer) is still edited directly. Don't edit the parts between `<!-- build:... -->` markers by hand; the build stops and tells you if that happens.
