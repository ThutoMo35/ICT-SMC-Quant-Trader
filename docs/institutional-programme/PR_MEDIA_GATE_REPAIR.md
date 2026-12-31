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
