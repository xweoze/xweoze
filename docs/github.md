# GitHub activity sources

The calendar covers 2025-12-11 through 2026-12-10, inclusive. The window ends on the current UTC date. GitHub assigns the day shown for each contribution. A refresh during the day can precede later activity.

## Contribution history

Monthly totals use the exact counts in the public calendar tooltips. The first and last months can be partial. Active days have at least one contribution. Peak day is the largest daily count. The calendar can include commits, issues, reviews, pull requests and anonymized private activity, depending on the account’s settings.

[Public profile](https://github.com/xweoze) · [GitHub counting rules](https://docs.github.com/en/account-and-profile/reference/profile-contributions-reference)

| Month | Contributions |
| --- | ---: |
| 2025-12 | 0 |
| 2026-01 | 0 |
| 2026-02 | 0 |
| 2026-03 | 6 |
| 2026-04 | 0 |
| 2026-05 | 2 |
| 2026-06 | 12 |
| 2026-07 | 0 |
| 2026-08 | 0 |
| 2026-09 | 0 |
| 2026-10 | 0 |
| 2026-11 | 34 |
| 2026-12 | 14 |

## Repository coverage

Repository and language counts use the owner’s public repository list at refresh (2026-12-10). Each repository with a primary language contributes one vote. Forks are eligible. Unclassified repositories appear in the public repository count only. Historical contribution counts can include activity in other owners’ repositories.

[Public repository list](https://api.github.com/users/xweoze/repos?type=owner&per_page=100) · [GitHub repository API](https://docs.github.com/en/rest/repos/repos#list-repositories-for-a-user)

| Repository | Primary language | Fork |
| --- | --- | --- |
| [real-time-monitoring-system](https://github.com/xweoze/real-time-monitoring-system) | Python | No |
| [xweoze](https://github.com/xweoze/xweoze) | Python | No |
| [xweoze.github.io](https://github.com/xweoze/xweoze.github.io) | JavaScript | No |

## Earlier cards

The November 26, 2026 snapshot showed 31 contributions and eight public repositories. Four had a primary language. The next day’s snapshot showed 43 contributions and three public repositories, all classified. The cards preserve what the sources returned on each date. The repository history does not identify the cause of the change.

[November 26 snapshot](https://github.com/xweoze/xweoze/blob/7151ae2ce816e259660123281e4be19f797b5f44/README.md) · [November 27 snapshot](https://github.com/xweoze/xweoze/blob/b5d95e268260d1f7c4b07f430a90bb0a47f2de46/README.md)

## Refresh

The existing profile workflow runs daily at 16:23 UTC. Changes to the credential or competition inventory, badge assets and generator code trigger it on the default branch. Published blog changes are picked up on the next run. The workflow also supports manual runs and the optional `blog-published` repository dispatch event.

To regenerate locally, install the packages in `scripts/growth-requirements.txt` and run `python3 scripts/update_stats.py`. The generator reads GitHub Pages’ active deployment and retrieves its post history. Set `BLOG_SOURCE` to reuse a complete local checkout of that revision. A source error aborts the refresh. A subsequent successful run updates the existing files.

[Back to profile](../README.md)
