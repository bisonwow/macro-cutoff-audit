# Macro Cutoff Audit / 宏观数据截点审计
A small, offline CLI to check whether a market snapshot met its report cutoff and whether a report's stated coverage matches its adoption list. Python 3.10+, standard library only.

## Quick start
```sh
python audit.py examples/snapshot.json examples/snapshot.csv examples/registry.json examples/adoption.json
python -m unittest -v
```

The synthetic demo intentionally reports gaps: 7 expected keys, 4 eligible, 3 adopted. The report claims 1 adopted key (an undercount of 2). One observation is stale, one arrives after cutoff, and one daily key is absent. Exit codes: 0 = complete and reconciled; 1 = usable audit with gaps or a count mismatch; 2 = unreadable or inconsistent inputs.

### Input contract
- Snapshot JSON: `schema: "macro_snapshot/1"`, `snapshot_id`, `report_date`, `phase` (`initial` or `final`), offset-aware `cutoff_at`, and `records`.
- CSV: the same records keyed by `series`, with the four snapshot metadata columns on every row. Extra JSON fields must also be present in CSV. Blank cells represent null; arrays/objects are JSON text. Row order is immaterial; duplicate keys and conflicting copies are errors.
- Each record carries `series`, `target_date`, `observed`, `value`, `unit`, offset-aware `retrieved_at_utc`, `source_url`, `quality` and `cutoff_status`. Optional `source_published_at_utc` is checked if present. Observation dates are calendar dates, not assumed quote times. The configured cutoff is inclusive.
- Registry JSON: an array of expected daily keys; leave weekly/periodic series outside it. Set `target_date` to the relevant market session before exporting.
- Adoption JSON: `snapshot_id`, `series` (array of keys used), and optional `reported_adopted_count`. The tool reconciles that manifest; it does not infer keys from prose, check values printed in the report, authenticate providers, determine trading holidays, or fetch anything online.

The snapshot, registry and adoption manifest can stay local. Only synthetic demo data are bundled. This is an audit tool, not a market-data feed, trading system or investment recommendation.

## 中文
输入同版 JSON/CSV、日频指标清单，以及日报实际采用的指标清单。输出「应有、截点有效、日报采用」三个数字和差异键；不拿周频补日频，不把截点后取得的值算进去。项目不访问行情接口、不需要账号，也不上传输入文件。

## License
MIT. See LICENSE.
