"""Pipeline Dataflow batch: JSONL du Data Lake -> BigQuery."""
import argparse, json
import apache_beam as beam
from apache_beam.options.pipeline_options import PipelineOptions, GoogleCloudOptions, StandardOptions

class Normalize(beam.DoFn):
    def process(self, line):
        try:
            x = json.loads(line)
            yield {
                "event_id": str(x.get("id") or f"{x.get('parcelle','unknown')}-{x.get('ts','')}"),
                "parcelle": str(x.get("parcelle", "INCONNUE")),
                "ts": str(x.get("ts", "")),
                "humidite_sol": float(x["humidite_sol"]) if x.get("humidite_sol") is not None else None,
                "debit_m3h": float(x["debit_m3h"]) if x.get("debit_m3h") is not None else None,
                "temperature": float(x["temperature"]) if x.get("temperature") is not None else None,
                "pluie_mm": float(x["pluie_mm"]) if x.get("pluie_mm") is not None else None,
                "source": "azure-blob",
                "ingested_at": None,
            }
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError(f"Ligne JSONL invalide: {exc}")

def run(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument('--input', required=True, help='gs://bucket/raw/*.jsonl')
    p.add_argument('--project', required=True)
    p.add_argument('--region', default='europe-west1')
    p.add_argument('--temp_location', required=True)
    p.add_argument('--dataset', default='irrigation')
    p.add_argument('--table', default='mesures')
    args, beam_args = p.parse_known_args(argv)
    opts = PipelineOptions(beam_args, save_main_session=True)
    gcp = opts.view_as(GoogleCloudOptions); gcp.project=args.project; gcp.region=args.region; gcp.temp_location=args.temp_location
    opts.view_as(StandardOptions).runner='DataflowRunner'
    schema = 'event_id:STRING,parcelle:STRING,ts:TIMESTAMP,humidite_sol:FLOAT,debit_m3h:FLOAT,temperature:FLOAT,pluie_mm:FLOAT,source:STRING,ingested_at:TIMESTAMP'
    with beam.Pipeline(options=opts) as pipe:
        (pipe | 'Read JSONL' >> beam.io.ReadFromText(args.input)
              | 'Normalize' >> beam.ParDo(Normalize())
              | 'Write BigQuery' >> beam.io.WriteToBigQuery(
                  f'{args.project}:{args.dataset}.{args.table}', schema=schema,
                  write_disposition=beam.io.BigQueryDisposition.WRITE_APPEND,
                  create_disposition=beam.io.BigQueryDisposition.CREATE_IF_NEEDED))

if __name__ == '__main__': run()
