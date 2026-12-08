"""Pipeline Apache Beam (meme code que Dataflow) execute en local.
Lit des lignes JSONL, les normalise, ecrit un JSONL propre pret pour bq load.
Pour passer sur Dataflow (compte avec facturation) : changer le runner et lire gs://..."""
import argparse, json
import apache_beam as beam
from apache_beam.options.pipeline_options import PipelineOptions

CHAMPS = ["humidite_sol", "debit_m3h", "temperature", "pluie_mm"]

def _num(v):
    return float(v) if v not in (None, "") else None

class Normalize(beam.DoFn):
    def process(self, line):
        try:
            x = json.loads(line)
            parcelle = x.get("parcelle_id", x.get("parcelle"))
            if parcelle is None or not x.get("ts"):
                raise ValueError("parcelle ou ts manquant")
            out = {"parcelle_id": int(parcelle) if str(parcelle).isdigit() else parcelle,
                   "ts": str(x["ts"]),
                   "source": x.get("source") or "pipeline-local"}
            out.update({k: _num(x.get(k)) for k in CHAMPS})
            if out["humidite_sol"] is not None and not 0 <= out["humidite_sol"] <= 100:
                raise ValueError("humidite hors plage")
            yield out
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            yield beam.pvalue.TaggedOutput("rejets", f"{exc} :: {line[:120]}")

def run(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--input", required=True)
    p.add_argument("--output", default="sortie/mesures_normalisees")
    args, beam_args = p.parse_known_args(argv)
    with beam.Pipeline(options=PipelineOptions(beam_args + ["--runner=DirectRunner"])) as pipe:
        res = (pipe | "Lire JSONL" >> beam.io.ReadFromText(args.input)
                    | "Normaliser" >> beam.ParDo(Normalize()).with_outputs("rejets", main="ok"))
        (res.ok | "En JSON" >> beam.Map(json.dumps)
                | "Ecrire" >> beam.io.WriteToText(args.output, file_name_suffix=".jsonl", shard_name_template=""))
        (res.rejets | "Ecrire rejets" >> beam.io.WriteToText(args.output + "_rejets", file_name_suffix=".txt", shard_name_template=""))

if __name__ == "__main__":
    run()
