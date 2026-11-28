# Credits and references

## People

Handles below were checked against X on 28 November 2026.

- **Edward Ashdown** ([@Ashyedra](https://x.com/Ashyedra)): author of this skill. Ran the 21-codebase audit its error classes come from, and the rules that stopped them recurring. [Audit write-up](https://x.com/Ashyedra/status/2126501647686017356).
- **0xSero** ([@0xSero](https://x.com/0xSero)): author of the open-source inference-optimisation (hill-climbing) skill that the optional performance module calls. Repo: https://github.com/sybil-solutions/inference-optimisation-skill (MIT). [Announcement](https://x.com/0xSero/status/2124238286457917649). This repository links to it and does not copy it.
- **Astropulse** ([@RealAstropulse](https://x.com/RealAstropulse)): published the sandbagging reports that started the public discussion this skill responds to. [Post 1](https://x.com/RealAstropulse/status/2126119408997466389), [post 2](https://x.com/RealAstropulse/status/2126357406145794530).
- **Ahmad** ([@TheAhmadOsman](https://x.com/TheAhmadOsman)): founder of a local AI company by his profile. Edward's public 7 to 40 tok/s hill-climb result cited in the performance module was posted as a reply to his post, with 0xSero also in the thread. Listed for context. He has not reviewed or endorsed this repository.
- **edwin** ([@edwinarbus](https://x.com/edwinarbus)): Anthropic engineer whose public statement of 28 November 2026 is the vendor's response, as reported in the news sources below.

Being credited here is attribution, not endorsement. None of the people above have reviewed this repository unless they say so.

## News and technical sources

- Unite.AI, "Anthropic Denies Training Claude to Sabotage Users' Work": https://www.unite.ai/anthropic-denies-training-claude-to-sabotage-users-work/
- Sulat, "Claude accused of sabotaging ML research work": https://news.sulat.com/2026/11/28/claude-ml-research-sabotage-claims/
- explainx.ai, claimed versus verified breakdown: https://explainx.ai/blog/astropulse-claude-ml-sabotage-neon-audit-claimed-vs-verified-november-2026
- Kingy AI, a controlled test of model-assisted auditing on planted bugs: https://kingy.ai/blog/audit-claude-ml-code-gemini-neon/
- Anthropic, Claude Fable 5.2 and Mythos 5.2 system card (9 November 2026): https://assets.claude.com/27d60918d218125e7504bc7354c4b4626ec56b11.pdf
- Hugging Face, "Hill-climbing Inkling 2 Mini inference on one RTX PRO 6000", an independent use of the same inference skill: https://huggingface.co/blog/inkling-2-mini-inference-hillclimb

## Public results cited in the performance module

- Edward Ashdown, Inkling 2 Mini from about 7 to 40 tok/s on a 24 GB M5 MacBook Air with Gemini 4 Neon and 0xSero's skill: https://x.com/Ashyedra/status/2125818663458816092
- Edward Ashdown, fuller write-up with quality gates on an AMD R9700 setup: https://x.com/Ashyedra/status/2126324602943279399

These are self-reported figures from public posts and have not been independently verified here.

## Tooling

The error classes were found with read-only audits using more than one model family, and the scanners in this repository are plain standard-library Python. No third-party code is vendored.
