# Learning record

Updated for 2026-12-12. Dates use Asia/Seoul. The activity counts cover 2025-12-13 through 2026-12-12, including both dates.

## How the chart works

The line starts with points from older records and steps up on the original publication or award date. Each publication or credential counts once. When a deployed article gains or loses a qualifying feature, only the change in points appears on the date the new version went live. A layout, tag, or cosmetic edit with identical evidence earns no points. For a renewal, keep the original award ID and earned date, then update its expiry and proof link. Each issuer and award title can appear only once. Expiration does not erase an earned milestone.

These are personal tracking weights. A post can earn one point for each of three observable features.

1. Published text in the article body.
2. Supporting material in the body. A code example, quoted passage, captioned figure, ordered procedure of two or more steps, or reviewed passage describing an action the author took qualifies once.
3. Support for the account. A named link to a specific resource, or a reviewed passage describing an observed result or an application of learning, qualifies once. Navigation, self-links, domain landing pages and bare GitHub user profiles do not qualify.

The same test applies across topics. Development can show code and a repository, reading can pair a passage with the book entry, experience can pair a captioned result with an event report, and study can pair steps with a manual. A prose-only review can earn the full three points with an exact passage describing the work and a different passage showing what the author observed or applied. For instance, a reading note might describe testing the book’s advice and explain the outcome. The scale measures visible documentation features. It cannot establish originality, competence or hiring prospects.

Optional human reviews store `article` (stable identity or canonical URL), `revision` (full SHA of a successful deployment), `criterion` (`action`, `result` or `application`) and `quote` (an exact passage from a body paragraph with normalized whitespace). Each passage earns at most one point. A review applies from that deployment while its passage is present. Structural evidence and reviewed text share the same point ceiling. [Reviewed passages](../data/article-reviews.json)

Verified awards use the issuer’s published level. This profile assigns the point weights below. A level without a documented weight earns one base point. New issuer scales can be added to the inventory with an official level reference. [Credential inventory](../data/certifications.json)

| Issuer and official levels | Profile points |
| --- | --- |
| [Amazon Web Services](https://aws.amazon.com/certification/) | Foundational 2, Associate 4, Professional 6, Specialty 4 |

The deployed blog supplies its complete search index and sitemap. The generator checks the post lists, canonical links and publication dates against the live article. Each successfully deployed Git tree supplies the published article bodies. The first public deployment earns the publication count. Later successful deployments apply only score differences, including decreases, on their actual deployment dates. Edits reverted between deployments, drafts and future-dated posts earn no points. The baseline is the earliest verified deployment retained in the receipt history. A removed article keeps its historic credit. Git renames share a stable identity. If a rewrite loses Git rename detection, the author can carry the original `profile_id` into the new front matter. Ambiguous lineage requires reconciliation. [Successful deployment receipts](../data/published-posts.json) · [Published index](https://xweoze.github.io/assets/js/data/search.json) · [Sitemap](https://xweoze.github.io/sitemap.xml) · [Blog repository](https://github.com/xweoze/xweoze.github.io)

## Scored records

| Date | Record | Points | Evidence |
| --- | --- | ---: | --- |
| 2026-12-10 | [Magic Glow Jazz Club 이용하는 방법](https://github.com/xweoze/xweoze.github.io/blob/d3097f7431e1b2facf42e608bd408a7bd27bcb50/_posts/2026-12-09-magic-glow-jazz-club-guide.md) | 0 | First public deployment · No qualifying features remain · [Read article](https://xweoze.github.io/posts/magic-glow-jazz-club-guide/) |
| 2026-11-26 | [GitHub에서 내 소개와 첫 글을 연결하는 법](https://github.com/xweoze/xweoze.github.io/blob/7d43f0f988eaced2d42f3f8ac02713b1f7fe1399/_posts/2026-11-26-profile-and-pages.md) | 3 | First public deployment · published text, procedure (3 numbered steps), [linked resource](https://github.com/xweoze/xweoze.github.io) |
| 2026-11-16 | [AWS Certified AI Practitioner](https://cp.certmetrics.com/amazon/en/public/verify/credential/aa8fdd3893f04520bfb62887f7ad2503) | 2 | Amazon Web Services · [Foundational](https://aws.amazon.com/certification/certified-ai-practitioner/) |

## Competition participation

The annual figure counts distinct events entered in the date window. Multiple rounds or results from one entry share an event ID. A blog mention, preparation or registration alone does not verify participation. For each verified entry, the ledger stores its `id`, `title`, participation `date` and public `source`. A dated source covering the entire period is needed to report an exact total, including zero. Coverage entries store inclusive `start`, `end` and `source` fields. Competitions contribute no learning points. [Competition ledger](../data/competitions.json)

The annual total is unknown. No publicly documented entries were found in this window.
