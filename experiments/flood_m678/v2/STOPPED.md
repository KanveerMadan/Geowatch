# M6–M8 v2 stopped (2026-12-03, owner's order)

Written by the round-3 session at the owner's request. **Why:** stopped together with round 3, which is replaced by the flood finish contract. No new jobs. Later numbers override earlier sections of STATUS.md where they differ.

## What was done
- **Seals** 2.0–2.3 (SEAL.md, tags `m678v2-seal-2.0` … `2.3`), metadata only. STATUS.md and SELECTION.md report no reserve label opened and no reserve score.
- **DEV only:** labels and tables built in part; corridor rule met on a skewed sample; ice-jam comparison incomplete (its stop was withdrawn). M7 DEV tables not started. Amendment 7 removed the four post-DEV proposals.
- **Main open problem:** label quality, see LABEL_FAILURES.md.

## Label QA part B (saved here)
- **κ:** 9 records in `label_qa_b.json`. Only one is a number, 0.0 (asdso:GA00000-3345), and STATUS.md says it means nothing because optical had no flooded cells there. 2 are null (no cell seen by both sensors) and 6 are "not computable" (one sensor family only).
- **Pictures:** 9 files in `qa_b_pictures/` with SHA256SUMS; verdicts in `label_qa_visual.csv`. Three drew the wrong sensor and their verdicts are withdrawn (GA00000-3345, 05ME005, 07CD005), so `label_qa_b.json` lists 6. Of those 6: 4 not plausible (two are one failure listed twice), 2 doubtful. The redraws never ran; nor did 3 more pictures.

## Where the caches are (not in git)
| folder | size | holds |
|---|---|---|
| `~/.cache/geowatch/m678v2/` | 435 MB | v2: sources 288 MB (some may not be redistributable), dev 108 MB, stac 40 MB, logs; `reserve/` is permission-locked and was not opened to write this note |
| `~/.cache/geowatch/flood_m678/` | 1.2 GB | v1: geoglows 1.0 GB, big 185 MB, stage 25 MB, other |
| `~/.cache/geowatch/m678_v2_leads/` | 17 MB | EMS / GFM lead lists |
