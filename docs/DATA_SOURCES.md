# Data Sources

ClinTrace supports multiple medical evidence sources, each with defined authority tiers, licences, and retrieval lanes.

## Authority tiers

| Tier | Description | Examples |
|------|-------------|----------|
| 1 | Australian government guidance / TGA / current AU clinical guidelines | TGA product information, local AU guidelines |
| 2 | WHO / NICE / reputable national guidelines / official international medicine labels | NICE, DailyMed SPL |
| 3 | Systematic reviews / meta-analyses / evidence syntheses | Cochrane-style reviews |
| 4 | RCTs / cohort studies / peer-reviewed clinical research | PubMed abstracts, PMC full text |
| 5 | MDWiki / general reference / trial registrations without results | WikiMed, ClinicalTrials.gov registry entries |

## Supported sources

### MDWiki / WikiMed (`wikimed`)

- **Lane:** background
- **Licence:** CC BY-SA — attribution required
- **Ingestion:** local Kiwix ZIM file via `medrag ingest wikimed --zim /path/to/file.zim`
- **Use:** general explanations only; never sole source for treatment or dosing

### Australian clinical guidelines (`guidelines_au`)

- **Lane:** australian_guidelines
- **Licence:** varies by publisher; user must hold appropriate licences (e.g. Therapeutic Guidelines)
- **Ingestion:** local PDF/DOCX/HTML via `medrag ingest guidelines --path ./data/raw/guidelines`

### International clinical guidelines (`guidelines_intl`)

- **Lane:** international_guidelines
- **Licence:** varies; NICE may require syndication licensing

### Australian medicine information (`medicine_au`)

- **Lane:** medicines
- **Organisation:** TGA / local product information
- **Ingestion:** `medrag ingest tga --path ./data/raw/tga`

### International medicine information (`medicine_intl`)

- **Lane:** medicines
- **Organisation:** DailyMed / FDA
- **Ingestion:** `medrag ingest dailymed --path ./data/raw/dailymed`

### PubMed (`pubmed`)

- **Lane:** literature
- **Licence:** NCBI metadata terms of use; full-text rights vary
- **Ingestion:** `medrag ingest pubmed-baseline` / `pubmed-updates` (requires NCBI credentials for production volumes)

### PubMed Central (`pmc`)

- **Lane:** literature
- **Licence:** per-article; check each article's licence before redistribution

### MeSH / RxNorm (`mesh`, `rxnorm`)

- **Lane:** terminology
- **Licence:** UMLS / NLM terms

### ClinicalTrials.gov (`clinicaltrials`)

- **Lane:** clinical_trials
- **Licence:** public data
- **Note:** trial registrations alone are insufficient for treatment recommendations

## Fixtures (development / demo)

Bundled JSON fixtures under `data/fixtures/` provide sample documents for local development and CI without downloading real datasets:

```bash
make seed-fixtures
# or
cd backend && uv run medrag seed fixtures
```

## Proprietary sources

ClinTrace **does not** bundle or automatically download:

- Therapeutic Guidelines (TG)
- Australian Medicines Handbook (AMH)
- UpToDate or other commercial clinical decision support products

Users must obtain licences separately and ingest permitted exports into `data/raw/` using the CLI.

## Source metadata preserved

For every document, ClinTrace stores:

- Source ID, organisation, authority tier
- Publication, update, and retrieval dates
- Licence string
- Retraction and supersession status
- External identifiers (PMID, PMCID, DOI)

## Attribution

The frontend source browser displays licence and attribution fields. Users are responsible for ensuring their intended use complies with each source licence. See also `docs/PRIVACY.md` and the README licence section.
