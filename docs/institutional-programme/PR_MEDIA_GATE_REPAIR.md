# F49 — repair failing PR security/test workflow

Exact v0.3.58 PR head `8e8a63979f9c800553d116c1ff0e9c87a9416fe8`
had three required green runs (research 52928838223, APEX 52928838220,
installer 52928838203). Windows quarantined media audit 52928838194
failed twice for separate reasons: nine missing-NumPy failures
(eight matched-ORB tests and one CPCV test) and one dependency advisory.
The previous exact run 52921187050 failed the same way. A clean local
test-only environment reproduced the nine missing-dependency failures.

The upstream [GitHub reviewed advisory CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)
lists Pillow <=13.0.0 and no patched version as of 31 Dec 2026. No
ignore rule, allowlist, gate bypass, vulnerable downgrade, or test
suppression is used. The vulnerability is not fixed in upstream Pillow.

The actual product capability formerly provided by Pillow was only image
container metadata. Replaced this import with a bounded standard-library
header inspector: PNG/APNG, JPEG, GIF, BMP, classic TIFF and WebP.
It validates bounded structures/lengths, dimensions, frame counts and
PNG chunk CRCs, reports declared colour encoding and observed EXIF
marker/pointer, and never decompresses pixel/EXIF data, executes codecs,
invokes subprocesses or treats header inspection as pixel validation.
Unsupported layouts stay unavailable/rejected rather than inferred; no
OCR, frame extraction or image transforms are newly enabled. Pixel codec
and Pillow quarantine remain; the compatibility `media` extra is empty
because header capability is now core.

The existing separate Windows workflow retains its audit artifact and
hard security gate and full strict pytest invocation, now with the
required ML, Parquet, document and broker test profiles and the legacy
media alias. It asserts NumPy/sklearn/PyArrow/pypdf are present and PIL
is absent. Direct user authorization is to repair PR runs, not enable
broker orders, installation, release or deployment.

Local minimal installed profile: previous image metadata absent and
invalid headers not rejected (16 red regressions). Replacement verifies
the six supported container families, animations, known/unknown EXIF
presence, malformed/truncated headers, CRC, dimensions, bounded counts,
unsupported image behavior and metadata's no-Pillow contract. Further
optional-media review including document XML parser F32 is not claimed
closed by image-header tests. Full native decoder/pixel support requires
separate qualification.

Final clean **non-editable** test profile `.[test,ml,parquet,documents,broker,media]`
installed; Pillow absent, required libraries imported and pip check passed.
All nine reproduced tests passed with their dependencies installed.
30 focused media tests (22 new) and 43 combined regression tests passed.
Full strict suite: 1,600 passed, 5 skipped, 18 warnings, zero failures
(including strict PytestUnraisableExceptionWarning enforcement).
Actual pip-audit reviewed the 83 external distributions in the installed
84-distribution environment and found zero known vulnerabilities. The
project's own non-PyPI distribution was explicitly unauditable by the
package advisory service rather than claimed independently audited.
Audit JSON SHA-256
`faadcd3c9ffed5c215f8bb97daad0b842a9ddb5ca40c0eae8ae00b99569c009f`.
Compile, package consistency, wheel and diff checks passed. Wheel contains
the replacement inspector and declares no Pillow requirement. Wheel SHA-256
`fef9446352bf20691f95dab30a19ce27e6937626740a24d9beabe614ddc2aaa0`.
New exact-head Windows runs must verify the combined profile independently.

## Windows-only follow-up v0.3.60

The v0.3.59 hosted media audit 52931446637 **passed dependency audit**
(CVE removed from installed graph), as did installer dependency audit
52931446634. Both full strict Windows test suites had precisely one
remaining failure (1,600 passed, four skipped): a one-byte truncated
`a.webp` was classified as plain text because the OS MIME registry did
not map WebP. Research 52931446698 and APEX 52931446627 passed.
The previous nine NumPy errors were absent.

Reproduced directly with the MIME registry returning no mapping.
Add explicit portable suffix mappings for all six supported image container
families plus ICO (unknown container metadata-only), case-insensitive,
with real content signatures still taking priority. This prevents a
malformed named image from silently becoming text purely because of OS
registry differences. Ten new no-registry regressions verify all
extensions, invalid-header rejection, unknown ICO behavior and signature
precedence. The original Windows truncation test stays unchanged.
No dependency audit rules or tests relaxed.

Final local profile v0.3.60: direct repro red, portable fallback and all
40 focused media tests passed; strict full suite 1,610 passed, five
skipped, 18 warnings. Compile/pip check/wheel/diff succeeded. Installed
profile still contains no Pillow and pip-audit reports zero known
vulnerabilities in 83 external distributions (local unpublished project
explicitly skipped). Audit SHA-256
`09910b5efa1f8b984db8e7ae3ab7574057913409766e7460b76d70c041fcda5c`;
wheel SHA-256
`b5f6572ceb24000e7d729662619ef147faa277238feffc8b815452590ad678dd`.
The exact new Windows checks must pass to close F49.
