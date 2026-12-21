# Units, Currencies, and Reference Governance (KadiPy 2.0.0)

| Field | Value |
|---|---|
| Status | Accepted for standard SI/mass units and explicit currency conversion; crop and market reference tables gated by `G4` / `DE-3` (2026-12-20) |
| Target branch | `refactor/v2.0.0` |
| Baseline SHA | `40e18f57cf497bd3fcd33437b1754a9a493451c6` |
| Governing ADRs | `ADR-0003`, `ADR-0004`, `ADR-0006` |
| Requirements | `FR-DA-31`, `FR-DA-32`, `FR-DA-33`, `FR-DA-34`, `FR-DA-35`, `CC-03`, `CC-13` |

## 1. Scope and Governance Split (`G4` Option A)

Per maintainer approval on 2026-12-20 (`G4` Option A):

- **Frozen and ready for implementation (`T9` generic normalization):**
  1. Standard mass units and exact conversion factors to kilogram (`FR-DA-31`, `FR-DA-32`).
  2. Explicit-rate currency conversion between `XOF`, `EUR`, and `USD` (`FR-DA-33`).
- **Explicitly blocked pending `G4` / `DE-3` resolution:**
  1. Built-in crop reference table (`to_crop_code`, `FR-DA-34`) and crop-specific local container weights (`tiya`, `boisseau`, `tine`, `caisse`, also impacting `FR-MA-08`).
  2. Built-in market reference table with canonical names, aliases, and sourced WGS84 coordinates (`to_market`, `FR-DA-35`).

Unsourced local measures present in legacy v1.2.2 (`"tiya": 1.5`, `"boisseau": 27.2`) and hardcoded legacy exchange rates (`EUR=655.957`, `USD=600`, `GBP=750`) are explicitly excluded from the v2.0.0 normalization contract.

## 2. Standard Mass Conversion Table (`FR-DA-31`, `FR-DA-32`)

All conversions in `kadi.processing.normalize.convert_units` convert from `from_unit` to `to_unit` (default `"kg"`) through the exact kilogram base factor:

$$\text{value}_{\text{to}} = \text{value}_{\text{from}} \times \frac{\text{factor\_kg}(\text{from\_unit})}{\text{factor\_kg}(\text{to\_unit})}$$

| Canonical unit key | Accepted aliases (case-insensitive, stripped) | Exact factor to `kg` | Definition / normative source |
|---|---|---|---|
| `kg` | `kilogram`, `kilograms`, `kilogramme`, `kilogrammes` | `1.0` | SI base unit of mass (BIPM SI Brochure) |
| `g` | `gram`, `grams`, `gramme`, `grammes` | `0.001` | SI submultiple (`10^-3 kg`, BIPM SI Brochure) |
| `t` | `tonne`, `tonnes`, `metric_ton`, `metric_tons`, `mt` | `1000.0` | Metric tonne (`10^3 kg`, BIPM SI Brochure) |
| `quintal` | `q`, `quintaux` | `100.0` | Metric quintal (`100 kg`, ISO/BIPM usage in agricultural statistics) |
| `lb` | `pound`, `pounds`, `livre`, `livres` | `0.45359237` | Exact international avoirdupois pound (1959 International Yard and Pound Agreement) |
| `sac_50kg` | `bag_50kg`, `sac50`, `sac_50` | `50.0` | Explicit 50 kg bag (`FR-DA-31`) |
| `sac_80kg` | `bag_80kg`, `sac80`, `sac_80` | `80.0` | Explicit 80 kg bag (`FR-DA-31`) |
| `sac_100kg` | `bag_100kg`, `sac100`, `sac_100` | `100.0` | Explicit 100 kg bag (`FR-DA-31`) |

### 2.1 Mass Conversion Rules

- Unit keys are matched after stripping surrounding whitespace and lowercasing.
- Any unit absent from the table above (including unverified local measures such as `"tiya"` or `"boisseau"`) MUST raise `ValidationError(argument="from_unit")` or `ValidationError(argument="to_unit")` whose message lists all canonical accepted units (`FR-DA-32`).
- Missing values (`NaN`, `pd.NA`) remain missing after conversion.
- Target column MUST be numeric (`int` or `float` logical type); non-numeric columns raise `ValidationError(argument="column")`.
- If `output_column` is `None`, the converted values replace `column` in the returned copy; callers are encouraged to pass an explicit unit-bearing `output_column` (for example `"mass_kg"`) to satisfy `CC-13`.

## 3. Explicit Currency Conversion Contract (`FR-DA-33`)

`kadi.processing.normalize.convert_currency` converts monetary values between supported ISO 4217 currencies using an explicit caller-supplied rate:

- **Supported currency codes (`Literal["XOF", "EUR", "USD"]`):**
  - `XOF` (West African CFA franc, BCEAO / UEMOA)
  - `EUR` (Euro)
  - `USD` (United States dollar)
- **Validation rules:**
  - `from_currency` and `to_currency` MUST belong to `{"XOF", "EUR", "USD"}` (`ValidationError(argument="from_currency" | "to_currency")`).
  - `rate` is mandatory (no default value, no implicit lookup, no network call).
  - `rate` MUST be a finite float strictly greater than `0.0` (`ValidationError(argument="rate")` if `rate is None`, `not math.isfinite(rate)`, or `rate <= 0`).
  - When `from_currency == to_currency`, `rate` MUST equal `1.0` (`ValidationError(argument="rate")` otherwise, preventing silent misconfiguration).
- **Rate direction (unambiguous):**
  `rate` ALWAYS expresses `1 <from_currency> = rate <to_currency>`, so:
  $$\text{value}_{\text{to}} = \text{value}_{\text{from}} \times \text{rate}$$
  Example: converting `EUR` to `XOF` with the UEMOA fixed parity uses `from_currency="EUR", to_currency="XOF", rate=655.957` (`1 EUR = 655.957 XOF`). Note that `kadi.processing` never hardcodes `655.957`; that documented constant belongs to `kadi.market.fx` (`FR-MA-22`).
- **Missing values:** `NaN` / `pd.NA` entries remain missing.
- **No hidden network I/O:** `convert_currency` is strictly pure and never queries Frankfurter or any remote service.

## 4. Reference Data Governance Gate (`G4` / `DE-3`)

### 4.1 Blocked Scope

Until `G4` / `DE-3` is approved by the maintainer with verified primary sources and redistribution licenses:

- **NO** built-in crop alias-to-FAO-code table is bundled in `kadi/processing/crops.py`.
- **NO** built-in market name-to-coordinates table is bundled in `kadi/processing/crops.py`.
- **NO** crop-dependent local container weight table (`tiya`, `boisseau`, `tine`, `caisse`) is bundled.
- Calling `to_crop_code(df, column=...)` without an explicit `mapping` or calling `to_market(df, column=...)` without an explicit `reference` MUST raise `ConfigurationError` (or remain blocked until `G4` delivers the approved tables), rather than silently inventing mappings or relying on unsourced legacy dictionaries.

### 4.2 Mandatory Provenance Schema for Future `G4` Approval

Every reference dataset proposed to close `G4` / `DE-3` MUST be accompanied by a provenance sheet containing all fields below before merge:

| Provenance field | Mandatory requirement |
|---|---|
| `dataset_id` | Unique stable identifier (e.g., `fao_cpc_crops_v1`, `benin_markets_v1`) |
| `primary_source` | Official publishing organization (e.g., FAOSTAT / FAO CPC, INSAE / INSTaD Benin, WFP VAM) |
| `source_url_or_citation` | Verifiable bibliographic reference or canonical URL |
| `publication_version_or_date` | Exact version number or publication date |
| `license` | Verified license explicitly permitting redistribution inside `kadipy` (MIT-compatible) |
| `geographic_coverage` | Country / region scope and CRS (`EPSG:4326` for any coordinates) |
| `conflict_resolution_rule` | Deterministic rule if a secondary source is used (provenance preserved per row) |
| `ambiguity_policy` | Deterministic handling of ambiguous aliases (never silent arbitrary selection) |
| `unknown_value_policy` | `FR-DA-34`: `ValidationError` for unknown crops; `FR-DA-35`: missing values + `WARNING` on logger `kadi` for unknown markets |
| `review_and_update_process` | Maintainer + domain expert sign-off procedure (see also `QU-5`) |
