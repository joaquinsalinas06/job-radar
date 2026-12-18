#!/usr/bin/env python3
"""Turn your 👍/👎/applied feedback into Kev's fine-tuning format (JSONL).

Usage: python scripts/export_kev_dataset.py [out.jsonl]
Fine-tuning itself is manual: see ~/dev/kev/skills and its README.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlmodel import Session, select

from apps.api.database import Feedback, Job, engine
from services.classify.kev import candidate_context, load_classifier_config


def main(out: str = "data/kev_dataset.jsonl") -> None:
    config, context = load_classifier_config(), candidate_context()
    with Session(engine) as session:
        latest = {f.job_id: f for f in session.exec(select(Feedback).order_by(Feedback.id))}
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8") as handle:
            for job_id, feedback in latest.items():
                if not (job := session.get(Job, job_id)):
                    continue
                question = {**config["questions"]["relevant"], "label": feedback.signal in ("up", "applied", "interview")}
                state = (f"CANDIDATE:\n{context}\n\nJOB POSTING:\nTitle: {job.title}\nCompany: {job.company}\n"
                         f"Location: {job.location or 'unknown'}\n{(job.description_clean or '')[:config['description_chars']]}")
                handle.write(json.dumps({"state": state, "questions": {"relevant": question}}, ensure_ascii=False) + "\n")
    print(f"{len(latest)} examples -> {out}")


if __name__ == "__main__":
    main(*sys.argv[1:2])
