# Original Office fixtures

The five files in this directory use AIDocPrep's own example content under the project's [MIT license](../../../LICENSE). The [corpus manifest](../../corpus_sources.json) records their SHA-256 values. They replace four GovDocs documents, the template-based Word sample and the exported Census workbook in the regression suite.

| File | Content and production |
| --- | --- |
| `payment-terms.doc` | Export of the [original payment example](../../../web/samples/payment-terms.docx) with LibreOffice Writer 26.8.3.1. The example covers character formatting and a two-cell table. |
| `dispatch.ppt` | Two original slides, exported from the flat ODF text in [rebuild.py](rebuild.py) with LibreOffice Impress 26.8.3.1. |
| `dispatch.rtf` | An original RTF snippet with an italic phrase, an underlined phrase and a separate footer. |
| `dispatch.xls` and `dispatch.xlsb` | Fictional shipment counts with sparse columns and number formats, written with SheetJS CE 0.20.3. The XLSB export omits the default theme and its references. |

## Recreate for review

Run from the project root with Python, Node.js, LibreOffice and a local installation of SheetJS CE 0.20.3. The script uses a temporary LibreOffice profile. It requires a new output directory and never edits the checked-in samples.

```sh
python tests/fixtures/synthetic/rebuild.py .scratch/fixture-review --soffice soffice --sheetjs .runtime/parity/office-tools/node_modules/xlsx
```

The script prints a SHA-256 value for each file. Office exporters can vary metadata and timestamps across builds. Review the generated files, metadata and conversion results before replacing any sample or updating a digest.

Verify the committed copies without downloading any external inputs.

```sh
python tests/fetch_corpus.py --check payment-terms.doc dispatch.ppt dispatch.rtf dispatch.xls dispatch.xlsb
```
