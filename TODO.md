<!-- Copyright (c) 2026 kogeler. SPDX-License-Identifier: MIT. -->

# Maintenance TODO

## Remove the Home Assistant-pinned orjson audit exception

- Status: `BLOCKED_UPSTREAM`; temporary risk accepted by the repository owner on 2026-12-19.
- Home Assistant 2026.12.2 requires `orjson==3.13.0` exactly. The raw audit reports
  `PYSEC-2026-4403`, `PYSEC-2026-4404`, `PYSEC-2026-4405`, and `PYSEC-2026-4406`, and no fixed
  orjson release exists.
- Home Assistant mitigates this itself: it also requires the patched `meteorjson` fork and
  `meteorjson-orjson`, whose startup hook redirects every `import orjson` to that fork, so the
  vulnerable distribution stays installed but is not the module that runs.
  `test_accepted_orjson_findings_rely_on_the_meteorjson_redirect` fails if that redirect stops
  applying while the exception remains.
- The FMI integration does not import or declare orjson. Its manifest dependency closure remains
  clean; the package enters only the complete development/test environment through Home Assistant
  Core.
- Do not override Home Assistant's exact pin locally; it would test an unsupported environment.
- The owner-approved exception is exact by package, version, and advisory ID in
  `.github/dependency-audit-exceptions.json`. New findings, changed affected versions, and stale
  exceptions remain blocking.

When Home Assistant drops or changes the orjson pin, or a fixed orjson release is selected, update
the Home Assistant/helper pair, regenerate the complete freeze, and require `make audit-raw`,
`make audit`, the full offline suite, and `make validate` to pass before removing this item and the
exception. The raw audit intentionally remains nonzero while the upstream pin is vulnerable; the
policy audit passes only for the exact accepted finding set.

Evidence rechecked 2026-12-19: [hash-collision advisory](https://osv.dev/vulnerability/PYSEC-2026-4403),
[string serialization overflow advisory](https://osv.dev/vulnerability/PYSEC-2026-4404),
[memoryview use-after-free advisory](https://osv.dev/vulnerability/PYSEC-2026-4405),
[nested-array overflow advisory](https://osv.dev/vulnerability/PYSEC-2026-4406), Home Assistant
2026.12.2 package metadata, the closed [Home Assistant orjson report](https://github.com/home-assistant/core/issues/197750),
and the merged [meteorjson replacement](https://github.com/home-assistant/core/pull/197772).
